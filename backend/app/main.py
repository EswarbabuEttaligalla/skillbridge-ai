import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.db.session import engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("skillbridge.http")
settings = get_settings()
if settings.sentry_dsn:
    try:
        import sentry_sdk

        sentry_sdk.init(
            dsn=settings.sentry_dsn,
            environment=settings.environment,
            traces_sample_rate=0.1,
            send_default_pii=False,
        )
    except ImportError:
        pass  # sentry-sdk optional; see requirements
_is_production = settings.environment == "production"

app = FastAPI(
    title=settings.app_name,
    version="0.9.0",
    docs_url=None if _is_production else "/docs",
    redoc_url=None if _is_production else "/redoc",
    openapi_url=None if _is_production else "/openapi.json",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-CSRF-Token"],
)


@app.middleware("http")
async def security_and_logging(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
    started = time.monotonic()
    response = await call_next(request)
    duration_ms = round((time.monotonic() - started) * 1000, 1)
    # Method/path/status only — never bodies, tokens or credentials.
    logger.info(
        "%s %s -> %s (%sms) request_id=%s",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
        request_id,
    )
    response.headers["X-Request-ID"] = request_id
    # API responses are JSON: deny all resource loading/framing. The dev-only
    # Swagger/ReDoc pages need their CDN assets, so they get a scoped policy
    # (docs are disabled in production).
    if request.url.path in ("/docs", "/redoc", "/openapi.json"):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; "
            "style-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; "
            "img-src 'self' data: https://fastapi.tiangolo.com; "
            "font-src 'self' https://cdn.jsdelivr.net data:; "
            "connect-src 'self'; frame-ancestors 'none'; base-uri 'none'"
        )
    else:
        response.headers["Content-Security-Policy"] = (
            "default-src 'none'; frame-ancestors 'none'; base-uri 'none'; "
            "form-action 'none'"
        )
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
    if _is_production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


@app.exception_handler(IntegrityError)
async def integrity_error_handler(request: Request, exc: IntegrityError):
    logger.warning("integrity error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=409, content={"detail": "That change conflicts with existing data"})


@app.exception_handler(PoolTimeoutError)
async def pool_exhaustion_handler(request: Request, exc: PoolTimeoutError):
    """QueuePool checkout timed out: every pooled connection is held by a
    concurrent request (see db_pool_* sizing in app/core/config.py).

    This is transient overload, not a server bug, so return a controlled
    503 with Retry-After instead of the generic 500 below. The detail is
    deliberately generic: pool sizes/limits are not leaked to clients.
    Logged as a warning without a traceback — under load this can fire
    repeatedly and exception logging would flood the log (and Sentry).
    Note /health and /ready draw from the same pool and already return
    their own 503 when they cannot check out a connection.
    """
    logger.warning("database pool exhausted on %s %s; returning 503", request.method, request.url.path)
    return JSONResponse(
        status_code=503,
        content={"detail": "The service is busy; please retry shortly"},
        headers={"Retry-After": str(max(1, round(settings.db_pool_timeout_seconds)))},
    )


@app.exception_handler(SQLAlchemyError)
async def database_error_handler(request: Request, exc: SQLAlchemyError):
    logger.exception("database error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "A database error occurred; please try again"})


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    logger.exception("unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, content={"detail": "An unexpected error occurred; please try again"})


app.include_router(api_router)


@app.get("/health", tags=["health"])
def health():
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        database = "ok"
    except SQLAlchemyError:
        return JSONResponse(
            status_code=503,
            content={
                "status": "degraded",
                "service": "skillbridge-api",
                "environment": settings.environment,
                "database": "unavailable",
            },
        )
    return {
        "status": "ok",
        "service": "skillbridge-api",
        "environment": settings.environment,
        "database": database,
    }


@app.get("/ready", tags=["health"])
def ready():
    """Readiness: database reachable, storage writable, Redis pinged when a
    Redis-backed feature is enabled. Unconfigured integrations are reported
    as such, never as healthy."""
    checks: dict[str, str] = {}
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except SQLAlchemyError:
        checks["database"] = "unavailable"
    if settings.storage_backend.lower() == "s3":
        checks["storage"] = "s3-configured" if settings.s3_bucket else "s3-misconfigured"
    else:
        try:
            from pathlib import Path

            root = Path(settings.storage_dir)
            root.mkdir(parents=True, exist_ok=True)
            probe = root / ".ready-probe"
            probe.write_text("ok")
            probe.unlink()
            checks["storage"] = "ok"
        except OSError:
            checks["storage"] = "unavailable"
    if settings.celery_enabled or settings.rate_limit_backend.lower() == "redis":
        try:
            import redis

            redis.Redis.from_url(settings.redis_url, socket_connect_timeout=2).ping()
            checks["redis"] = "ok"
        except Exception:
            checks["redis"] = "unavailable"
    else:
        checks["redis"] = "not-configured"
    checks["email"] = settings.email_provider
    checks["ai"] = "local-deterministic"  # strict zero-cost: no external AI
    degraded = any(v in ("unavailable", "s3-misconfigured") for v in checks.values())
    return JSONResponse(
        status_code=503 if degraded else 200,
        content={"status": "degraded" if degraded else "ready", "checks": checks},
    )
