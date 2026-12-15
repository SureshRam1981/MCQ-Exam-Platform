from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

INSECURE_DEFAULT_SECRET = "change-me-in-production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="GMEP_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Generic MCQ Examination Platform"
    environment: str = "development"  # development | test | production
    database_url: str = "sqlite:///./data/gmep.db"
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "INFO"
    log_json: bool = False

    # Database pool (ignored for SQLite)
    db_pool_size: int = 10
    db_max_overflow: int = 10
    db_pool_recycle_seconds: int = 1800
    db_statement_timeout_ms: int = 30000

    # Storage: must be a volume shared by every web and worker instance.
    upload_dir: str = "./data/uploads"
    max_upload_size_mb: int = 50
    max_pdf_pages: int = 300
    low_text_char_threshold: int = 30
    parser_version: str = "0.1.0"

    # Background jobs. inline=True runs jobs inside the request (development/tests only).
    inline_jobs: bool = False
    job_poll_seconds: float = 2.0
    job_lease_seconds: int = 900
    job_max_tries: int = 3
    sweep_interval_seconds: int = 60

    # Auth
    secret_key: str = INSECURE_DEFAULT_SECRET
    session_ttl_minutes: int = 480
    cookie_secure: bool = False
    allow_self_registration: bool = False
    min_password_length: int = 10
    max_failed_logins: int = 5
    lockout_minutes: int = 15
    bootstrap_admin_email: str | None = None
    bootstrap_admin_password: str | None = None

    # HTTP
    allowed_hosts: str = "*"  # comma-separated
    enable_docs: bool = True

    @property
    def is_production(self) -> bool:
        return self.environment.lower() == "production"

    @property
    def sqlite_path(self) -> Path | None:
        prefix = "sqlite:///"
        if self.database_url.startswith(prefix):
            raw_path = self.database_url[len(prefix):]
            if raw_path == ":memory:":
                return None
            return Path(raw_path)
        return None

    @property
    def host_list(self) -> list[str]:
        return [h.strip() for h in self.allowed_hosts.split(",") if h.strip()]

    def production_problems(self) -> list[str]:
        """Settings that are unsafe when several instances serve real users."""
        problems = []
        if self.secret_key == INSECURE_DEFAULT_SECRET or len(self.secret_key) < 32:
            problems.append("GMEP_SECRET_KEY must be set to a random value of 32+ characters "
                            "(identical on every instance).")
        if self.database_url.startswith("sqlite"):
            problems.append("SQLite cannot be shared by multiple instances; use PostgreSQL.")
        if self.inline_jobs:
            problems.append("GMEP_INLINE_JOBS must be false; run the worker process instead.")
        if not self.cookie_secure:
            problems.append("GMEP_COOKIE_SECURE must be true (serve over HTTPS).")
        return problems


@lru_cache
def get_settings() -> Settings:
    return Settings()


def validate_for_startup(settings: Settings) -> None:
    if settings.is_production:
        problems = settings.production_problems()
        if problems:
            raise RuntimeError("Unsafe production configuration:\n- " + "\n- ".join(problems))
