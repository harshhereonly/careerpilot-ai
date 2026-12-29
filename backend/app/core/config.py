from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# backend/app/core/config.py -> repository root, so the root `.env` is found from any cwd.
ROOT_DIR = Path(__file__).resolve().parents[3]

_POSTGRES_SCHEMES = ("postgresql://", "postgres://")
DEFAULT_MATCH_WEIGHTS: dict[str, float] = {
    "skills": 35.0,
    "role": 25.0,
    "experience": 15.0,
    "education": 10.0,
    "location": 10.0,
    "other": 5.0,
}


class Settings(BaseSettings):
    """Runtime configuration: process environment first, then the root `.env` file.

    Nothing secret has a default. An unset value stays empty and the code that needs it must
    fail loudly instead of silently falling back to a guessable credential.
    """

    model_config = SettingsConfigDict(env_file=ROOT_DIR / ".env", extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    log_json: bool = False

    database_url: SecretStr = SecretStr("")
    db_pool_size: int = Field(default=5, ge=1, le=50)
    db_max_overflow: int = Field(default=5, ge=0, le=50)
    redis_url: SecretStr = SecretStr("")
    secrets_encryption_key: SecretStr = SecretStr("")

    supabase_url: str = ""
    supabase_jwks_url: str = ""
    supabase_jwt_secret: SecretStr = SecretStr("")
    # Server-only Supabase secret key (sb_secret_...), used for one thing: deleting a user's
    # sign-in when they delete their account. Optional; never sent to the browser.
    supabase_secret_key: SecretStr = SecretStr("")
    jwt_audience: str = "authenticated"
    jwt_leeway_seconds: int = Field(default=10, ge=0, le=60)

    # Public (browser-safe) key. The backend forwards the caller's own token with it to Supabase
    # Storage, so storage RLS applies to every file operation; no service-role key is needed.
    supabase_publishable_key: str = ""
    storage_resumes_bucket: str = "resumes"
    storage_documents_bucket: str = "documents"
    max_upload_bytes: int = Field(default=5 * 1024 * 1024, ge=1024, le=50 * 1024 * 1024)

    # Requests per minute per client address, across the whole API. 0 turns the limit off.
    rate_limit_per_minute: int = Field(default=120, ge=0, le=10_000)

    # Comma separated in the environment. Empty means "no cross-origin access".
    cors_origins: Annotated[list[str], NoDecode] = Field(default_factory=list)
    # The web app's address, used to send people back after Google sign-in for Gmail.
    frontend_url: str = ""

    # --- AI. Only Gemini is implemented; others plug in behind app.core.ai.AIProvider.
    ai_provider: Literal["gemini", "none"] = "gemini"
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = "gemini-2.5-flash"

    # --- Opportunity discovery (Phase 4).
    discovery_interval_hours: int = Field(default=6, ge=1, le=168)
    discovery_sources: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["arbeitnow", "greenhouse", "lever", "adzuna"]
    )
    # Public job boards of companies that publish them (board tokens / company slugs).
    greenhouse_boards: Annotated[list[str], NoDecode] = Field(default_factory=list)
    lever_companies: Annotated[list[str], NoDecode] = Field(default_factory=list)
    adzuna_app_id: str = ""
    adzuna_app_key: SecretStr = SecretStr("")
    adzuna_countries: Annotated[list[str], NoDecode] = Field(default_factory=lambda: ["in"])
    adzuna_queries: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["intern", "software engineer", "developer", "data analyst"]
    )
    # Matching (Phase 6): component weights as name:points pairs, and the score a listing needs
    # before it is shown to a user as a match.
    match_weights: Annotated[dict[str, float], NoDecode] = Field(
        default_factory=lambda: dict(DEFAULT_MATCH_WEIGHTS)  # fmt: skip
    )
    match_min_score: int = Field(default=35, ge=0, le=100)
    discovery_max_pages: int = Field(default=3, ge=1, le=20)
    opportunity_expiry_days: int = Field(default=45, ge=1, le=365)
    # Lets a scheduler (e.g. a GitHub Actions cron) start a discovery run over HTTP.
    cron_secret: SecretStr = SecretStr("")

    # --- Email discovery and company research (Phases 10-11).
    hunter_api_key: SecretStr = SecretStr("")
    tavily_api_key: SecretStr = SecretStr("")
    serper_api_key: SecretStr = SecretStr("")
    # Per-user daily caps on metered calls, so one account cannot drain a shared plan.
    email_lookup_daily_limit: int = Field(default=25, ge=0, le=1000)
    research_daily_limit: int = Field(default=10, ge=0, le=500)
    ai_daily_limit: int = Field(default=60, ge=0, le=2000)

    # --- Gmail (Phase 15).
    google_oauth_client_id: str = ""
    google_oauth_client_secret: SecretStr = SecretStr("")
    google_oauth_redirect_uri: str = ""
    # Hard ceiling on emails per user per day, above whatever the user sets.
    gmail_daily_send_cap: int = Field(default=25, ge=1, le=200)

    @field_validator(
        "discovery_sources",
        "greenhouse_boards",
        "lever_companies",
        "adzuna_countries",
        mode="before",
    )
    @classmethod
    def _split_list(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip().lower() for item in value.split(",") if item.strip()]
        return value

    @field_validator("adzuna_queries", mode="before")
    @classmethod
    def _split_queries(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip() for item in value.split(",") if item.strip()]
        return value

    @field_validator("match_weights", mode="before")
    @classmethod
    def _parse_weights(cls, value: object) -> object:
        if isinstance(value, str):
            pairs = [item.split(":", 1) for item in value.split(",") if ":" in item]
            return {name.strip(): float(points) for name, points in pairs}
        return value

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        if isinstance(value, str):
            return [item.strip().rstrip("/") for item in value.split(",") if item.strip()]
        return value

    @field_validator("supabase_url", "supabase_jwks_url")
    @classmethod
    def _clean_url(cls, value: str) -> str:
        return value.strip().rstrip("/")

    @property
    def sqlalchemy_database_url(self) -> str:
        """DATABASE_URL normalised for SQLAlchemy with psycopg 3, the driver this project ships."""
        url = self.database_url.get_secret_value().strip()
        for scheme in _POSTGRES_SCHEMES:
            if url.startswith(scheme):
                return "postgresql+psycopg://" + url[len(scheme) :]
        return url

    @property
    def jwt_issuer(self) -> str | None:
        return f"{self.supabase_url}/auth/v1" if self.supabase_url else None

    @property
    def jwks_url(self) -> str | None:
        if self.supabase_jwks_url:
            return self.supabase_jwks_url
        if self.supabase_url:
            return f"{self.supabase_url}/auth/v1/.well-known/jwks.json"
        return None


@lru_cache
def get_settings() -> Settings:
    return Settings()
