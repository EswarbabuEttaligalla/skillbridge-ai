"""Admin email/AI status indicators: boolean-only, no credential leakage."""

import app.core.config as config_module
from app.core.config import Settings


def _settings(**overrides):
    base = dict(
        email_provider="smtp",
        email_from="no-reply@example.com",
        smtp_host="smtp.example.com",
        smtp_username="mailer@example.com",
        smtp_password="dummy-test-value-not-real",
    )
    base.update(overrides)
    return Settings(**base)


def test_smtp_configured_requires_all_parts():
    assert _settings().smtp_configured is True
    assert _settings(email_provider="console").smtp_configured is False
    assert _settings(smtp_host="").smtp_configured is False
    assert _settings(smtp_username=" ").smtp_configured is False
    assert _settings(smtp_password="").smtp_configured is False
    assert _settings(email_from="").smtp_configured is False


def test_admin_system_smtp_configured_no_leakage(client, admin_headers, monkeypatch):
    monkeypatch.setattr(config_module, "get_settings", lambda: _settings())
    res = client.get("/api/v1/admin/system", headers=admin_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["email_provider"] == "smtp"
    assert body["smtp_configured"] is True
    assert "last_email_sent_at" in body
    assert "dummy-test-value-not-real" not in res.text
    assert "smtp.example.com" not in res.text
    assert "mailer@example.com" not in res.text

    monkeypatch.setattr(
        config_module, "get_settings", lambda: _settings(smtp_password="")
    )
    body = client.get("/api/v1/admin/system", headers=admin_headers).json()
    assert body["smtp_configured"] is False


def test_admin_configuration_ai_engine_local(client, admin_headers):
    res = client.get("/api/v1/admin/configuration", headers=admin_headers)
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["ai_engine"] == "local-deterministic-nlp"
    assert body["external_ai_calls"] is False
    assert "openai" not in res.text.lower()


def test_seed_admin_empty_name_falls_back(client, monkeypatch):
    import scripts.seed_admin as seed
    from app.db.session import SessionLocal
    from app.services import core as svc

    monkeypatch.setenv("SEED_ADMIN_EMAIL", "seeded-admin@example.com")
    monkeypatch.setenv("SEED_ADMIN_PASSWORD", "GranitePeak88!Long")
    monkeypatch.setenv("SEED_ADMIN_NAME", "   ")
    monkeypatch.delenv("SEED_ADMIN_ALLOW_ADDITIONAL", raising=False)
    seed.main()
    db = SessionLocal()
    try:
        admin = svc.get_user_by_email(db, "seeded-admin@example.com")
        assert admin is not None
        assert admin.full_name == "Platform Admin"
    finally:
        db.close()
