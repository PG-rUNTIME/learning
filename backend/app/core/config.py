"""Application settings, read from environment variables (and a .env file).

Every setting can be overridden with an environment variable of the same name
(upper case). Model choices live separately in ``config/models.yml``.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- General -----------------------------------------------------------------
    environment: Literal["development", "test", "staging", "production"] = "development"
    app_name: str = "Learner Licence Tutor"
    api_prefix: str = "/v1"
    log_level: str = "INFO"
    log_json: bool = True
    # Comma-separated in the environment, e.g. CORS_ORIGINS=http://localhost:3000,https://app.example.com
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["http://localhost:3000"])
    public_base_url: str = "http://localhost:8000"
    trust_proxy_headers: bool = False  # set true when running behind a load balancer / reverse proxy
    # Shared with the web app's server. When it matches, the API believes the web app's X-Client-IP header,
    # so per-IP limits apply to each learner rather than to the web server as a whole.
    web_proxy_secret: str = ""

    # --- Storage -----------------------------------------------------------------
    database_url: str = "sqlite+aiosqlite:///./dev.db"
    db_pool_size: int = 10
    db_max_overflow: int = 20
    redis_url: str | None = None  # enables shared rate limits + the background worker
    media_dir: Path = BASE_DIR / "media"  # question pictures; served at /media
    media_base_url: str | None = None  # set to a CDN/S3 URL to serve pictures from there

    # --- Security ----------------------------------------------------------------
    jwt_secret: SecretStr = SecretStr("change-me-in-production-please-32b+")
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 30
    refresh_token_days: int = 30
    admin_api_key: SecretStr | None = None  # for content/admin endpoints
    # Optional Google sign-in ("Sign in with Google"): the OAuth client ID(s) from Google Cloud Console.
    google_client_ids: Annotated[list[str], NoDecode] = Field(default_factory=list)
    # Optional: only allow these email domains, e.g. ALLOWED_EMAIL_DOMAINS=gmail.com. Empty = any address.
    allowed_email_domains: Annotated[list[str], NoDecode] = Field(default_factory=list)
    # These *Google* accounts become admins when they sign in with Google (Google has verified the email).
    # Email + password accounts are made admin with `llb make-admin you@example.com`.
    admin_emails: Annotated[list[str], NoDecode] = Field(default_factory=list)
    # Email + password accounts (sign up, then sign in). On by default.
    password_login_enabled: bool = True
    password_min_length: int = 8
    # Phone + one-time-code sign-in for apps. Off by default.
    phone_login_enabled: bool = False
    otp_length: int = 6
    otp_ttl_seconds: int = 300
    otp_max_attempts: int = 5
    otp_provider: Literal["console", "whatsapp", "twilio_sms"] = "console"
    default_country_code: str = "263"  # Zimbabwe; used to normalise local numbers

    # --- Rate limiting -------------------------------------------------------------
    rate_limit_per_minute: int = 120
    otp_requests_per_hour: int = 5
    tutor_requests_per_minute: int = 10

    # --- Quiz rules ----------------------------------------------------------------
    mock_test_questions: int = 25
    mock_test_pass_mark: int = 22
    mock_test_minutes: int = 8
    practice_default_questions: int = 10

    # --- Free tier / entitlements ----------------------------------------------------
    free_questions_per_day: int = 20
    free_tutor_questions_per_day: int = 5
    free_mock_tests_total: int = 1
    free_course_modules: int = 3  # free learners get the first N course modules; a pass unlocks the rest
    final_exam_questions: int = 25

    # --- LLM ---------------------------------------------------------------------
    models_config_path: Path = BASE_DIR / "config" / "models.yml"
    llm_enabled: bool = True
    rag_top_k: int = 5
    rag_min_score: float = 0.25  # cosine similarity below this counts as "not found"
    embedding_dim: int = 1536  # must match the embedding model in models.yml

    # --- WhatsApp Cloud API ---------------------------------------------------------
    whatsapp_enabled: bool = False
    whatsapp_api_version: str = "v23.0"
    whatsapp_phone_number_id: str | None = None
    whatsapp_access_token: SecretStr | None = None
    whatsapp_app_secret: SecretStr | None = None  # verifies X-Hub-Signature-256
    whatsapp_verify_token: SecretStr | None = None  # webhook subscription handshake
    whatsapp_otp_template: str = "otp_code"  # approved authentication template name
    whatsapp_template_language: str = "en"

    # --- SMS (optional OTP channel) --------------------------------------------------
    twilio_account_sid: str | None = None
    twilio_auth_token: SecretStr | None = None
    twilio_from_number: str | None = None

    # --- Payments (Paynow Zimbabwe) ----------------------------------------------------
    paynow_integration_id: str | None = None
    paynow_integration_key: SecretStr | None = None
    paynow_auth_email: str | None = None
    paynow_result_url: str | None = None  # defaults to {public_base_url}{api_prefix}/payments/paynow/result
    paynow_return_url: str | None = None
    plans: dict[str, dict] = Field(
        default_factory=lambda: {
            "week": {"label": "7-day pass", "amount": "2.00", "currency": "USD", "days": 7},
            "month": {"label": "30-day pass", "amount": "5.00", "currency": "USD", "days": 30},
        }
    )

    @field_validator("cors_origins", "google_client_ids", "allowed_email_domains", "admin_emails", mode="before")
    @classmethod
    def _split_list(cls, v):
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                import json

                return json.loads(v)
            return [item.strip() for item in v.split(",") if item.strip()]
        return v

    @field_validator("allowed_email_domains", "admin_emails")
    @classmethod
    def _lower(cls, v: list[str]) -> list[str]:
        return [x.lower().lstrip("@") for x in v]

    @property
    def is_production(self) -> bool:
        return self.environment in ("production", "staging")

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")

    def validate_for_production(self) -> list[str]:
        """Return a list of configuration problems that must be fixed before going live."""
        problems = []
        if self.jwt_secret.get_secret_value().startswith("change-me") or len(
            self.jwt_secret.get_secret_value()
        ) < 32:
            problems.append("JWT_SECRET must be a random value of at least 32 characters")
        if self.is_sqlite:
            problems.append("DATABASE_URL must point at PostgreSQL (SQLite is for development only)")
        if self.phone_login_enabled and self.otp_provider == "console":
            problems.append("OTP_PROVIDER=console prints codes to the log; use whatsapp or twilio_sms")
        if not self.admin_api_key:
            problems.append("ADMIN_API_KEY must be set to protect the admin endpoints")
        if not (self.password_login_enabled or self.google_client_ids or self.phone_login_enabled):
            problems.append("No sign-in method is enabled (password, Google or phone)")
        if self.whatsapp_enabled and not (
            self.whatsapp_app_secret and self.whatsapp_verify_token and self.whatsapp_access_token
        ):
            problems.append("WhatsApp is enabled but its secrets are incomplete")
        return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()
