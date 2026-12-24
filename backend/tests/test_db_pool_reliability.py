"""Phase 2 DB reliability: pool sizing, session release, pool-exhaustion 503.

All isolated unit/mock tests: no production (or any network) database is
touched. The only real pool exercised is a throwaway in-memory SQLite
QueuePool created inside the test.
"""

import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError
from sqlalchemy.pool import QueuePool

from app.core.config import Settings
from app.db import session as db_session


def _settings(**overrides) -> Settings:
    # _env_file=None + explicit development env: isolated from the real
    # environment/.env and from production fail-fast checks.
    return Settings(_env_file=None, environment="development", **overrides)


# --- sizing / calculation -------------------------------------------------


def test_default_pool_cap_is_15_per_process():
    """1 Render instance x 1 uvicorn worker x (5 + 10) = 15 max client
    connections to the Neon pooler. Baseline 5 retained, overflow closed
    on return. See the calculation in app/core/config.py."""
    settings = _settings()
    assert settings.db_pool_size == 5
    assert settings.db_max_overflow == 10
    assert settings.db_pool_size + settings.db_max_overflow == 15
    assert settings.db_pool_timeout_seconds == 5.0
    assert settings.db_pool_recycle_seconds == 300
    assert settings.db_connect_timeout_seconds == 10


@pytest.mark.parametrize(
    "overrides",
    [
        {"db_pool_size": 0},
        {"db_pool_size": 21},
        {"db_max_overflow": -1},
        {"db_max_overflow": 21},
        {"db_pool_size": 20, "db_max_overflow": 11},  # total 31 > 30 ceiling
        {"db_pool_timeout_seconds": 0},
        {"db_pool_timeout_seconds": 31},
        {"db_pool_recycle_seconds": 30},
        {"db_connect_timeout_seconds": 0},
    ],
)
def test_pool_settings_reject_unsafe_values(overrides):
    with pytest.raises(ValidationError):
        _settings(**overrides)


def test_pool_settings_accept_total_at_ceiling():
    settings = _settings(db_pool_size=15, db_max_overflow=15)
    assert settings.db_pool_size + settings.db_max_overflow == 30


def test_postgres_engine_uses_configured_pool(monkeypatch):
    captured = {}

    def fake_create_engine(url, **kwargs):
        captured["url"] = url
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(db_session, "create_engine", fake_create_engine)
    settings = _settings(
        db_pool_size=4,
        db_max_overflow=6,
        db_pool_timeout_seconds=3.0,
        db_pool_recycle_seconds=240,
        db_connect_timeout_seconds=7,
    )
    db_session._engine("postgresql+psycopg://u:p@host-pooler.example/neondb", settings)
    assert captured["pool_size"] == 4
    assert captured["max_overflow"] == 6
    assert captured["pool_timeout"] == 3.0
    assert captured["pool_recycle"] == 240
    assert captured["pool_pre_ping"] is True
    assert captured["pool_use_lifo"] is True
    assert captured["connect_args"] == {"connect_timeout": 7}


def test_sqlite_engine_gets_no_queuepool_only_args(monkeypatch):
    captured = {}

    def fake_create_engine(url, **kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(db_session, "create_engine", fake_create_engine)
    db_session._engine("sqlite:///./dev.db", _settings())
    assert "pool_size" not in captured
    assert "max_overflow" not in captured
    assert captured["pool_pre_ping"] is True


# --- session release ------------------------------------------------------


class _FakeSession:
    def __init__(self, rollback_error=None):
        self.closed = 0
        self.rolled_back = 0
        self._rollback_error = rollback_error

    def rollback(self):
        self.rolled_back += 1
        if self._rollback_error is not None:
            raise self._rollback_error

    def close(self):
        self.closed += 1


def _install_fake_session(monkeypatch, fake):
    monkeypatch.setattr(db_session, "SessionLocal", lambda: fake)


def test_get_db_closes_session_on_success(monkeypatch):
    fake = _FakeSession()
    _install_fake_session(monkeypatch, fake)
    gen = db_session.get_db()
    assert next(gen) is fake
    with pytest.raises(StopIteration):
        next(gen)
    assert fake.closed == 1
    assert fake.rolled_back == 0


def test_get_db_rolls_back_and_closes_on_error(monkeypatch):
    fake = _FakeSession()
    _install_fake_session(monkeypatch, fake)
    gen = db_session.get_db()
    next(gen)
    with pytest.raises(RuntimeError, match="endpoint failed"):
        gen.throw(RuntimeError("endpoint failed"))
    assert fake.rolled_back == 1
    assert fake.closed == 1


def test_get_db_rollback_failure_does_not_mask_original_error(monkeypatch):
    fake = _FakeSession(rollback_error=SQLAlchemyError("db gone"))
    _install_fake_session(monkeypatch, fake)
    gen = db_session.get_db()
    next(gen)
    with pytest.raises(PoolTimeoutError):
        gen.throw(PoolTimeoutError("QueuePool limit reached"))
    assert fake.closed == 1


# --- real QueuePool behaviour (in-memory SQLite, isolated) ----------------


def _tiny_pool_engine(pool_size=1, max_overflow=0, pool_timeout=0.2):
    return create_engine(
        "sqlite://",
        poolclass=QueuePool,
        pool_size=pool_size,
        max_overflow=max_overflow,
        pool_timeout=pool_timeout,
        pool_pre_ping=True,
        connect_args={"check_same_thread": False},
    )


def test_pool_exhaustion_times_out_bounded_then_recovers_after_release():
    engine = _tiny_pool_engine()
    try:
        held = engine.connect()
        held.execute(text("SELECT 1"))
        started = time.monotonic()
        with pytest.raises(PoolTimeoutError):
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
        # Bounded by pool_timeout, not a hang.
        assert time.monotonic() - started < 2.0
        held.close()
        # Released connection is reusable immediately.
        with engine.connect() as conn:
            assert conn.execute(text("SELECT 1")).scalar() == 1
    finally:
        engine.dispose()


def test_concurrent_checkouts_never_exceed_pool_cap():
    cap = 3  # pool_size 2 + max_overflow 1
    engine = _tiny_pool_engine(pool_size=2, max_overflow=1, pool_timeout=5)
    lock = threading.Lock()
    state = {"active": 0, "peak": 0}

    def worker():
        with engine.connect() as conn:
            with lock:
                state["active"] += 1
                state["peak"] = max(state["active"], state["peak"])
            try:
                conn.execute(text("SELECT 1"))
                time.sleep(0.05)  # hold the connection like a slow request
            finally:
                with lock:
                    state["active"] -= 1

    try:
        with ThreadPoolExecutor(max_workers=10) as executor:
            list(executor.map(lambda _: worker(), range(10)))
    finally:
        engine.dispose()
    assert state["peak"] <= cap
    assert state["active"] == 0


# --- controlled 503 on exhaustion -----------------------------------------


def _app_with_real_handlers() -> FastAPI:
    from app.main import database_error_handler, pool_exhaustion_handler

    app = FastAPI()
    app.add_exception_handler(PoolTimeoutError, pool_exhaustion_handler)
    app.add_exception_handler(SQLAlchemyError, database_error_handler)

    @app.get("/pool-exhausted")
    def pool_exhausted():
        raise PoolTimeoutError(
            "QueuePool limit of size 5 overflow 10 reached, connection timed out"
        )

    @app.get("/db-error")
    def db_error():
        raise SQLAlchemyError("some other database failure")

    return app


def test_pool_exhaustion_returns_503_with_retry_after_and_no_leak():
    with TestClient(_app_with_real_handlers(), raise_server_exceptions=False) as client:
        res = client.get("/pool-exhausted")
    assert res.status_code == 503
    assert res.headers["Retry-After"] == "5"
    assert res.json() == {"detail": "The service is busy; please retry shortly"}
    assert "QueuePool" not in res.text


def test_other_database_errors_still_return_500():
    with TestClient(_app_with_real_handlers(), raise_server_exceptions=False) as client:
        res = client.get("/db-error")
    assert res.status_code == 500


def test_pool_handler_is_wired_on_the_real_app():
    from app.main import app, pool_exhaustion_handler

    assert app.exception_handlers[PoolTimeoutError] is pool_exhaustion_handler
