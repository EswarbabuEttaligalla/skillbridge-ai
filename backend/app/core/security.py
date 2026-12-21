import hashlib
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.core.config import get_settings

# Argon2id, OWASP-recommended parameters (19 MiB, 2 iterations, parallelism 1).
_hasher = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)

_COMMON_PASSWORDS = {
    "password123",
    "password1234",
    "1234567890",
    "qwerty1234",
    "letmein123",
    "admin12345",
    "student123",
    "welcome123",
    "changeme123",
    "skillbridge",
}


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False
    except Exception:  # malformed stored hash: fail closed, never raise to caller
        return False


def password_needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except Exception:
        return False


# Verified against when the account does not exist, so login timing does not
# reveal whether an email is registered.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(32))


def verify_dummy_password(password: str) -> None:
    verify_password(password, _DUMMY_HASH)


def validate_password_strength(password: str, *, email: str = "", full_name: str = "") -> str | None:
    """Return an error message, or None when the password is acceptable."""
    if len(password) < 10:
        return "Password must be at least 10 characters"
    if not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        return "Password must contain at least one letter and one number"
    lowered = password.lower()
    if lowered in _COMMON_PASSWORDS:
        return "That password is too common; choose something less predictable"
    local = email.split("@")[0].lower() if email else ""
    if local and len(local) >= 4 and local in lowered:
        return "Password must not contain your email name"
    first = full_name.strip().split(" ")[0].lower() if full_name.strip() else ""
    if first and len(first) >= 4 and first in lowered:
        return "Password must not contain your name"
    return None


def create_access_token(user_id: uuid.UUID, role: str) -> str:
    settings = get_settings()
    now = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(minutes=settings.access_token_minutes),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    payload = jwt.decode(token, settings.jwt_secret, algorithms=[settings.jwt_algorithm])
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("Not an access token")
    return payload


def new_opaque_token() -> str:
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()
