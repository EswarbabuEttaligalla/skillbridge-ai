from functools import lru_cache

from pydantic import field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEV_JWT_SECRET = "dev-only-change-me-in-production-please-32chars"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "SkillBridge AI API"
    environment: str = "development"

    @field_validator("environment", mode="before")
    @classmethod
    def _normalize_environment(cls, value):
        # "Production"/" PRODUCTION " must not bypass production fail-fast
        # checks (or dev-token gating) that compare against lowercase.
        return value.strip().lower() if isinstance(value, str) else value
    # Production MUST set a PostgreSQL URL, e.g.
    # postgresql+psycopg://user:pass@host:5432/skillbridge
    # SQLite default exists only so local dev/tests run with zero setup.
    database_url: str = "sqlite:///./skillbridge_dev.db"
    jwt_secret: str = DEV_JWT_SECRET
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    cookie_secure: bool = False  # set true behind HTTPS
    # Development-only: return verification/reset tokens in API responses so
    # the flow can be exercised before an email provider is wired (Phase 9).
    expose_dev_tokens: bool = False
    auth_rate_limit_per_minute: int = 30
    ai_rate_limit_per_minute: int = 60
    resume_rate_limit_per_minute: int = 10
    # Per-account failed-login throttle (credential stuffing), plus
    # tighter buckets for token/password endpoints. Refresh is generous:
    # the frontend calls it on session restore and access-token expiry.
    login_failed_rate_limit_per_minute: int = 10
    sensitive_auth_rate_limit_per_minute: int = 10
    refresh_rate_limit_per_minute: int = 60
    # Email: "console" logs that a message would be sent (never the token);
    # a real provider plugs into app/services/email.py without auth changes.
    email_provider: str = "console"
    email_from: str = "no-reply@skillbridge.example.com"
    frontend_url: str = "http://localhost:5173"
    # Phase 2+ platform settings
    storage_dir: str = "./private_storage"
    max_resume_mb: int = 5
    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = ""  # defaults to redis_url
    celery_enabled: bool = False  # enable when a worker + Redis are running
    embedding_provider: str = "local-tfidf"  # local deterministic retrieval only
    # Infrastructure integrations (all optional; safe local defaults)
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_use_tls: bool = True
    smtp_timeout_seconds: int = 10  # per SMTP socket operation; email runs in background
    storage_backend: str = "local"  # local | s3
    s3_bucket: str = ""
    s3_endpoint_url: str = ""
    s3_region: str = ""
    rate_limit_backend: str = "memory"  # memory | redis
    clamav_host: str = ""
    clamav_port: int = 3310
    clamav_required: bool = False  # fail closed when scanning is configured
    sandbox_mode: str = "local"  # local | container | disabled (public free-tier hosting)
    sentry_dsn: str = ""

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def smtp_configured(self) -> bool:
        """Boolean-only SMTP readiness; never exposes credential values."""
        return (
            self.email_provider.strip().lower() == "smtp"
            and bool(self.smtp_host.strip())
            and bool(self.smtp_username.strip())
            and bool(self.smtp_password.strip())
            and bool(self.email_from.strip())
        )

    @property
    def dev_tokens_enabled(self) -> bool:
        return self.expose_dev_tokens and self.environment == "development"

    @model_validator(mode="after")
    def _fail_fast_in_production(self) -> "Settings":
        if self.environment == "production":
            problems = []
            if self.jwt_secret == DEV_JWT_SECRET or len(self.jwt_secret) < 32:
                problems.append("JWT_SECRET must be a unique secret of at least 32 characters")
            if self.database_url.startswith("sqlite"):
                problems.append("DATABASE_URL must point to PostgreSQL in production")
            if self.expose_dev_tokens:
                problems.append("EXPOSE_DEV_TOKENS must be false in production")
            if not self.cookie_secure:
                problems.append("COOKIE_SECURE must be true in production (HTTPS)")
            frontend = self.frontend_url.strip().rstrip("/")
            if not frontend.startswith("https://") or "localhost" in frontend or "127.0.0.1" in frontend:
                problems.append(
                    "FRONTEND_URL must be the public https frontend origin "
                    "in production (email verification/reset links are built "
                    "from it); localhost is not allowed"
                )
            if self.sandbox_mode.strip().lower() != "disabled":
                problems.append(
                    "SANDBOX_MODE must be disabled in production until secure container isolation exists"
                )
            if "*" in self.cors_origin_list:
                problems.append("CORS_ORIGINS must not contain * with credentialed cookies")
            if problems:
                raise ValueError("Unsafe production configuration: " + "; ".join(problems))
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
