"""Regression: email delivery must never block or break auth.

Production showed 60-90s registration hangs/502s: verification email was
sent synchronously inside the register request (SMTP timeout 15s per socket
operation). Email now runs as a background task after the response.
"""

import time

import pytest
from fastapi import BackgroundTasks

import app.api.v1.auth as auth_mod
from tests.conftest import auth_headers, register_student


class FailingEmail:
    def send_verification_email(self, *, to, token):
        raise OSError("smtp unreachable")

    def send_password_reset_email(self, *, to, token):
        raise OSError("smtp unreachable")

    def send_notification_email(self, **kwargs):
        raise OSError("smtp unreachable")


class SlowEmail:
    def __init__(self):
        self.sent = []

    def send_verification_email(self, *, to, token):
        time.sleep(3)
        self.sent.append(to)

    def send_password_reset_email(self, *, to, token):
        time.sleep(3)
        self.sent.append(to)

    def send_notification_email(self, **kwargs):
        pass


def test_queue_email_registers_background_task_not_inline():
    background = BackgroundTasks()
    user = type("U", (), {"id": "u1", "email": "a@example.com"})()
    auth_mod._queue_email(background, user, "verify_email", "raw-token")
    assert len(background.tasks) == 1
    assert background.tasks[0].func is auth_mod._deliver_email


def test_deliver_email_failure_never_raises(monkeypatch):
    monkeypatch.setattr(auth_mod, "get_email_service", lambda: FailingEmail())
    # Must swallow SMTP failure (audited/recorded), never propagate.
    auth_mod._deliver_email("00000000-0000-0000-0000-000000000001", "a@example.com", "verify_email", "t")


def test_register_succeeds_when_smtp_fails_and_stays_unverified(client, monkeypatch):
    monkeypatch.setattr(auth_mod, "get_email_service", lambda: FailingEmail())
    body = register_student(client, email="smtp-fail@example.com")
    assert body["user"]["is_email_verified"] is False  # never silently verified
    headers = auth_headers(body)
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200


def test_register_with_slow_smtp_still_completes(client, monkeypatch):
    slow = SlowEmail()
    monkeypatch.setattr(auth_mod, "get_email_service", lambda: slow)
    body = register_student(client, email="smtp-slow@example.com")
    assert body["access_token"]
    # Background task ran (TestClient drains it) and delivered exactly once.
    assert slow.sent == ["smtp-slow@example.com"]


def test_login_invalid_and_refresh_flow(client):
    body = register_student(client, email="flow@example.com")
    bad = client.post("/api/v1/auth/login", json={"email": "flow@example.com", "password": "WrongPass42!"})
    assert bad.status_code == 401
    ok = client.post("/api/v1/auth/login", json={"email": "flow@example.com", "password": "RiverStone42!"})
    assert ok.status_code == 200
    refreshed = client.post("/api/v1/auth/refresh", json={})
    assert refreshed.status_code == 200
    assert refreshed.json()["access_token"]
    assert body["user"]["email"] == "flow@example.com"


def test_forgot_password_smtp_failure_still_202(client, monkeypatch):
    register_student(client, email="forgot@example.com")
    monkeypatch.setattr(auth_mod, "get_email_service", lambda: FailingEmail())
    res = client.post("/api/v1/auth/forgot-password", json={"email": "forgot@example.com"})
    assert res.status_code == 202
    # Unknown account: identical response, no enumeration.
    res2 = client.post("/api/v1/auth/forgot-password", json={"email": "nobody@example.com"})
    assert res2.status_code == 202
    assert res2.json()["detail"] == res.json()["detail"]


def test_database_failure_fails_fast_not_hang(client, monkeypatch):
    def boom(*args, **kwargs):
        raise RuntimeError("database unavailable")

    monkeypatch.setattr(auth_mod.svc, "authenticate", boom)
    start = time.monotonic()
    with pytest.raises(RuntimeError):
        client.post("/api/v1/auth/login", json={"email": "x@example.com", "password": "RiverStone42!"})
    assert time.monotonic() - start < 10
