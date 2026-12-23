import logging
import time
import uuid
from collections import defaultdict, deque

import jwt
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.security import decode_access_token
from app.db.session import get_db
from app.models.entities import Role, User

logger = logging.getLogger("skillbridge.permissions")

_bearer = HTTPBearer(auto_error=False)


# Paths a must-change-password account may still use (plus login/logout,
# which do not depend on get_current_user).
_MUST_CHANGE_ALLOWED = {"/api/v1/auth/me", "/api/v1/auth/change-password"}


def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Authentication required")
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired access token") from None
    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account not found or inactive")
    if user.must_change_password and request.url.path not in _MUST_CHANGE_ALLOWED:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            {
                "code": "must_change_password",
                "message": "You must change your temporary password before continuing",
            },
        )
    return user


def require_roles(*roles: Role):
    def dependency(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "You do not have access to this resource")
        return user

    return dependency


# Rate limiting: Redis-backed when RATE_LIMIT_BACKEND=redis (shared across
# instances), otherwise in-memory per process. Redis failures fall back to
# the in-memory limiter rather than failing open.
_hits: dict[str, deque] = defaultdict(deque)
_redis_client = None


def _get_redis():
    global _redis_client
    if _redis_client is None:
        import redis

        _redis_client = redis.Redis.from_url(
            get_settings().redis_url, socket_connect_timeout=2, socket_timeout=2
        )
    return _redis_client


def _redis_rate_limited(key: str, limit: int, client=None) -> bool:
    """Sliding-window check in Redis. Returns True when the limit is hit."""
    import time as _time

    client = client or _get_redis()
    now_ms = int(_time.time() * 1000)
    import uuid as _uuid

    member = f"{now_ms}-{_uuid.uuid4().hex}"
    pipe = client.pipeline()
    pipe.zremrangebyscore(key, 0, now_ms - 60_000)
    pipe.zcard(key)
    pipe.zadd(key, {member: now_ms})
    pipe.pexpire(key, 60_000)
    _removed, count, _added, _exp = pipe.execute()
    return count >= limit


def _enforce_rate_limit(key: str, limit: int) -> None:
    """Redis-backed when configured; in-memory fallback on Redis failure
    (never fails open)."""
    settings = get_settings()
    if settings.rate_limit_backend.lower() == "redis":
        try:
            if _redis_rate_limited(f"ratelimit:{key}", limit):
                raise HTTPException(
                    status.HTTP_429_TOO_MANY_REQUESTS,
                    "Too many requests; please wait a minute",
                )
            return
        except HTTPException:
            raise
        except Exception:
            logger.warning("Redis rate limiter unavailable; using in-memory fallback")
    now = time.monotonic()
    window = _hits[key]
    while window and window[0] < now - 60:
        window.popleft()
    if len(window) >= limit:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, "Too many requests; please wait a minute")
    window.append(now)


def auth_rate_limit(request: Request) -> None:
    settings = get_settings()
    key = f"auth:{request.client.host if request.client else 'unknown'}:{request.url.path}"
    _enforce_rate_limit(key, settings.auth_rate_limit_per_minute)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def sensitive_auth_rate_limit(request: Request) -> None:
    """Tighter per-IP bucket for verify/reset token endpoints."""
    settings = get_settings()
    _enforce_rate_limit(
        f"sensitive:{_client_ip(request)}:{request.url.path}",
        settings.sensitive_auth_rate_limit_per_minute,
    )


def refresh_rate_limit(request: Request) -> None:
    settings = get_settings()
    _enforce_rate_limit(f"refresh:{_client_ip(request)}", settings.refresh_rate_limit_per_minute)


def change_password_rate_limit(request: Request, user: User = Depends(get_current_user)) -> None:
    """Per-account bucket: current-password guessing is throttled."""
    settings = get_settings()
    _enforce_rate_limit(f"change-password:{user.id}", settings.sensitive_auth_rate_limit_per_minute)


# --- peek/record/clear primitives for per-account failed-login throttling ---
def rate_limit_count(key: str) -> int:
    settings = get_settings()
    if settings.rate_limit_backend.lower() == "redis":
        try:
            import time as _time

            client = _get_redis()
            now_ms = int(_time.time() * 1000)
            pipe = client.pipeline()
            pipe.zremrangebyscore(f"ratelimit:{key}", 0, now_ms - 60_000)
            pipe.zcard(f"ratelimit:{key}")
            _removed, count = pipe.execute()
            return int(count)
        except Exception:
            logger.warning("Redis rate limiter unavailable; using in-memory fallback")
    now = time.monotonic()
    window = _hits[key]
    while window and window[0] < now - 60:
        window.popleft()
    return len(window)


def record_rate_limit_hit(key: str) -> None:
    settings = get_settings()
    if settings.rate_limit_backend.lower() == "redis":
        try:
            import time as _time
            import uuid as _uuid

            client = _get_redis()
            now_ms = int(_time.time() * 1000)
            pipe = client.pipeline()
            pipe.zadd(f"ratelimit:{key}", {f"{now_ms}-{_uuid.uuid4().hex}": now_ms})
            pipe.pexpire(f"ratelimit:{key}", 60_000)
            pipe.execute()
            return
        except Exception:
            logger.warning("Redis rate limiter unavailable; using in-memory fallback")
    _hits[key].append(time.monotonic())


def clear_rate_limit(key: str) -> None:
    settings = get_settings()
    if settings.rate_limit_backend.lower() == "redis":
        try:
            _get_redis().delete(f"ratelimit:{key}")
            return
        except Exception:
            logger.warning("Redis rate limiter unavailable; using in-memory fallback")
    _hits.pop(key, None)


def resume_rate_limit(user: User = Depends(get_current_user)) -> None:
    """Per-user bucket shared by resume upload + reprocess (both trigger
    document extraction/parsing, so they share one allowance)."""
    settings = get_settings()
    _enforce_rate_limit(f"resume:{user.id}", settings.resume_rate_limit_per_minute)


def ai_rate_limit(request: Request, user: User = Depends(get_current_user)) -> None:
    """Per-user rate limit for AI/intelligence endpoints.

    Keyed by user id + path, so one student's activity cannot exhaust
    another student's allowance or touch their data.
    """
    settings = get_settings()
    _enforce_rate_limit(f"ai:{user.id}:{request.url.path}", settings.ai_rate_limit_per_minute)
