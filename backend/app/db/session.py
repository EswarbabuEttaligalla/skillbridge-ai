import logging

from sqlalchemy import create_engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import Settings, get_settings

logger = logging.getLogger("skillbridge.db")


class Base(DeclarativeBase):
    pass


def _engine(url: str, settings: Settings | None = None):
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False}, pool_pre_ping=True)
    settings = settings or get_settings()
    # Fail fast instead of hanging requests when the database is waking or
    # unreachable (observed 60-90s auth hangs): bounded connect + pool wait,
    # recycled connections for free-tier Postgres that suspends when idle.
    # Sizing rationale and the max-connections calculation live with the
    # db_pool_* settings in app/core/config.py (default cap 5 + 10 = 15
    # per process; production runs a single uvicorn worker).
    # pool_pre_ping stays unconditionally on: after Neon scale-to-zero a
    # pooled connection may be dead, and the ping turns that into a
    # transparent reconnect instead of a failed request.
    # pool_use_lifo reuses the most recently returned connection first, so
    # the working set stays warm and older idle connections age out via
    # pool_recycle instead of being handed out stale.
    # No statement_timeout connect option: startup parameters are not
    # reliably honoured through Neon's PgBouncer transaction pooling.
    return create_engine(
        url,
        connect_args={"connect_timeout": settings.db_connect_timeout_seconds},
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout_seconds,
        pool_recycle=settings.db_pool_recycle_seconds,
        pool_use_lifo=True,
    )


settings = get_settings()
engine = _engine(settings.database_url, settings)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)


def get_db():
    """Request-scoped session. FastAPI caches this dependency per request,
    so get_current_user and the endpoint share one session/connection.

    The connection is checked out on first query and held until close()
    (a session holds its transaction for the whole request), so release
    must be unconditional: rollback on error returns the connection clean,
    and close() in finally runs on success, HTTPException and crashes.
    A failing rollback (e.g. DB already gone) must never mask the original
    error, which the exception handlers in app.main classify (pool
    exhaustion -> 503, other DB errors -> 500).
    """
    db = SessionLocal()
    try:
        yield db
    except Exception:
        try:
            db.rollback()
        except SQLAlchemyError:
            logger.warning("session rollback failed during error handling; closing anyway")
        raise
    finally:
        db.close()
