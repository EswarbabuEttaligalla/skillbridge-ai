"""Provider-independent email service.

Auth code depends only on ``EmailService``. Phase 1 ships a console
implementation that records that a message would be sent — it never logs the
action token or link. A real provider (SES, SendGrid, SMTP, ...) implements
the same two methods and is selected with EMAIL_PROVIDER, with no changes to
authentication flows. Email delivery must not be claimed to work until a
real provider is configured and verified (Phase 9).
"""

import logging
import ssl
from typing import Protocol

from app.core.config import get_settings

logger = logging.getLogger("skillbridge.email")


def record_delivery(*, to: str, kind: str, provider: str, status: str, error_type=None) -> None:
    """Best-effort delivery log for admin monitoring. Never stores tokens,
    links or credentials, and never breaks the calling workflow."""
    try:
        from app.db.session import SessionLocal
        from app.models.ecosystem import EmailDelivery

        db = SessionLocal()
        try:
            db.add(
                EmailDelivery(
                    recipient=to, kind=kind, provider=provider, status=status, error_type=error_type
                )
            )
            db.commit()
        finally:
            db.close()
    except Exception:  # logging must not break email/auth flows
        logger.warning("could not record email delivery attempt (%s)", kind)


class EmailService(Protocol):
    def send_verification_email(self, *, to: str, token: str) -> None: ...
    def send_password_reset_email(self, *, to: str, token: str) -> None: ...
    def send_notification_email(self, *, to: str, subject: str, body: str, kind: str) -> None: ...


class ConsoleEmailService:
    """Development stand-in: logs intent only, never secrets."""

    def send_verification_email(self, *, to: str, token: str) -> None:
        logger.info("verification email queued for %s (console provider; not delivered)", to)
        record_delivery(to=to, kind="verify_email", provider="console", status="console")

    def send_password_reset_email(self, *, to: str, token: str) -> None:
        logger.info("password reset email queued for %s (console provider; not delivered)", to)
        record_delivery(to=to, kind="reset_password", provider="console", status="console")

    def send_notification_email(self, *, to: str, subject: str, body: str, kind: str) -> None:
        logger.info("notification email (%s) queued for %s (console; not delivered)", kind, to)
        record_delivery(to=to, kind=kind, provider="console", status="console")


class SmtpEmailService:
    """Real SMTP delivery (STARTTLS by default). Requires SMTP_HOST and a
    verified sender; delivery is only proven once tested against a real
    server with real credentials."""

    def __init__(self, smtp_factory=None):
        self._settings = get_settings()
        self._smtp_factory = smtp_factory  # injectable for unit tests

    def _send(self, *, to: str, subject: str, body: str, kind: str = "notification") -> None:
        try:
            self._send_inner(to=to, subject=subject, body=body)
        except Exception as exc:
            record_delivery(to=to, kind=kind, provider="smtp", status="failed", error_type=type(exc).__name__)
            raise
        record_delivery(to=to, kind=kind, provider="smtp", status="sent")

    def _send_inner(self, *, to: str, subject: str, body: str) -> None:
        import smtplib
        from email.message import EmailMessage

        settings = self._settings
        if not settings.smtp_host:
            raise RuntimeError("EMAIL_PROVIDER=smtp requires SMTP_HOST")
        message = EmailMessage()
        message["From"] = settings.email_from
        message["To"] = to
        message["Subject"] = subject
        message.set_content(body)
        factory = self._smtp_factory or smtplib.SMTP
        with factory(settings.smtp_host, settings.smtp_port, timeout=settings.smtp_timeout_seconds) as server:
            if settings.smtp_use_tls:
                server.starttls(context=ssl.create_default_context())
            if settings.smtp_username:
                server.login(settings.smtp_username, settings.smtp_password)
            server.send_message(message)
        logger.info("email sent via SMTP to %s", to)

    def send_verification_email(self, *, to: str, token: str) -> None:
        link = f"{self._settings.frontend_url.rstrip('/')}/verify-email?token={token}"
        self._send(
            to=to,
            subject="Verify your SkillBridge AI account",
            body=f"Welcome to SkillBridge AI.\n\nVerify your email:\n{link}\n\n"
            "This link expires in 48 hours. If you did not register, ignore this email.",
            kind="verify_email",
        )

    def send_password_reset_email(self, *, to: str, token: str) -> None:
        link = f"{self._settings.frontend_url.rstrip('/')}/reset-password?token={token}"
        self._send(
            to=to,
            subject="Reset your SkillBridge AI password",
            body=f"Reset your password:\n{link}\n\n"
            "This link expires in 2 hours and can be used once. "
            "If you did not request this, ignore this email.",
            kind="reset_password",
        )

    def send_notification_email(self, *, to: str, subject: str, body: str, kind: str) -> None:
        self._send(to=to, subject=subject, body=body, kind=kind)


def get_email_service() -> EmailService:
    provider = get_settings().email_provider.lower()
    if provider == "console":
        return ConsoleEmailService()
    if provider == "smtp":
        return SmtpEmailService()
    raise RuntimeError(f"Unknown EMAIL_PROVIDER '{provider}'. Supported: console, smtp.")
