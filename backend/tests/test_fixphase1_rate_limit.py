"""Fix Phase 1 item 13: per-account login + sensitive auth throttling."""

from app.core import permissions
from app.core.config import get_settings
from tests.conftest import auth_headers, register_student


def test_failed_login_throttled_per_account(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "login_failed_rate_limit_per_minute", 3)
    permissions._hits.clear()
    register_student(client, email="victim@example.com", password="GranitePeak88!")
    register_student(client, email="bystander@example.com", password="GranitePeak88!")
    for _ in range(3):
        res = client.post(
            "/api/v1/auth/login", json={"email": "victim@example.com", "password": "WrongPass123"}
        )
        assert res.status_code == 401
    # Even the correct password is now throttled for this account...
    res = client.post(
        "/api/v1/auth/login", json={"email": "victim@example.com", "password": "GranitePeak88!"}
    )
    assert res.status_code == 429, res.text
    # ...but another account is unaffected.
    ok = client.post(
        "/api/v1/auth/login", json={"email": "bystander@example.com", "password": "GranitePeak88!"}
    )
    assert ok.status_code == 200
    permissions._hits.clear()


def test_successful_login_clears_failed_attempts(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "login_failed_rate_limit_per_minute", 3)
    permissions._hits.clear()
    register_student(client, email="recover@example.com", password="GranitePeak88!")
    for _ in range(2):
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "recover@example.com", "password": "WrongPass123"},
            ).status_code
            == 401
        )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "recover@example.com", "password": "GranitePeak88!"},
        ).status_code
        == 200
    )
    # Counter cleared: two more failures do not trip the limit of 3.
    for _ in range(2):
        assert (
            client.post(
                "/api/v1/auth/login",
                json={"email": "recover@example.com", "password": "WrongPass123"},
            ).status_code
            == 401
        )
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"email": "recover@example.com", "password": "GranitePeak88!"},
        ).status_code
        == 200
    )
    permissions._hits.clear()


def test_sensitive_auth_endpoints_throttled(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "sensitive_auth_rate_limit_per_minute", 2)
    monkeypatch.setattr(get_settings(), "refresh_rate_limit_per_minute", 2)
    permissions._hits.clear()
    body = register_student(client, email="throttle@example.com", password="GranitePeak88!")
    h = auth_headers(body)
    # verify-email: invalid tokens still count toward the throttle.
    for _ in range(2):
        assert (
            client.post("/api/v1/auth/verify-email", json={"token": "invalid-token-value"}).status_code == 400
        )
    assert client.post("/api/v1/auth/verify-email", json={"token": "invalid-token-value"}).status_code == 429
    # reset-password likewise (separate path bucket).
    for _ in range(2):
        res = client.post(
            "/api/v1/auth/reset-password",
            json={"token": "invalid-token-value", "new_password": "WillowStream66!"},
        )
        assert res.status_code == 400
    res = client.post(
        "/api/v1/auth/reset-password",
        json={"token": "invalid-token-value", "new_password": "WillowStream66!"},
    )
    assert res.status_code == 429
    # change-password throttled per user.
    for _ in range(2):
        res = client.post(
            "/api/v1/auth/change-password",
            headers=h,
            json={"current_password": "WrongPass123", "new_password": "WillowStream66!"},
        )
        assert res.status_code == 400
    res = client.post(
        "/api/v1/auth/change-password",
        headers=h,
        json={"current_password": "WrongPass123", "new_password": "WillowStream66!"},
    )
    assert res.status_code == 429
    # refresh throttled per IP (generous default, tight here).
    permissions._hits.clear()
    assert client.post("/api/v1/auth/refresh", json={}).status_code == 200
    assert client.post("/api/v1/auth/refresh", json={}).status_code == 200
    assert client.post("/api/v1/auth/refresh", json={}).status_code == 429
    permissions._hits.clear()
