"""Production FRONTEND_URL validation and email-link generation."""

import pytest
from pydantic import ValidationError

from app.core.config import Settings

PROD = dict(
    environment="production",
    database_url="postgresql+psycopg://u:p@host:5432/db",
    jwt_secret="x" * 40,
    cookie_secure=True,
    expose_dev_tokens=False,
    sandbox_mode="disabled",
    _env_file=None,
)


def test_production_rejects_localhost_frontend_url():
    with pytest.raises(ValidationError, match="FRONTEND_URL"):
        Settings(**PROD, frontend_url="http://localhost:5173")


def test_production_accepts_public_https_frontend_url():
    s = Settings(**PROD, frontend_url="https://skillbridge-ai-flax-zeta.vercel.app")
    assert s.frontend_url.startswith("https://")


def test_verification_link_uses_frontend_url_without_double_slash(monkeypatch):
    from app.core.config import get_settings
    from app.services.email import SmtpEmailService

    sent = {}

    class FakeSMTP:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def starttls(self, context=None):
            pass

        def login(self, *a):
            pass

        def send_message(self, message):
            sent["body"] = message.get_content()

    settings = get_settings()
    monkeypatch.setattr(settings, "frontend_url", "https://skillbridge-ai-flax-zeta.vercel.app/")
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.com")
    SmtpEmailService(smtp_factory=FakeSMTP).send_verification_email(to="student@example.com", token="tok123")
    assert "https://skillbridge-ai-flax-zeta.vercel.app/verify-email?token=tok123" in sent["body"]
    assert "localhost" not in sent["body"]
