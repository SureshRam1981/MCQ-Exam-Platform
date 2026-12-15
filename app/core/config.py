from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="GMEP_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Generic MCQ Examination Platform"
    environment: str = "development"
    database_url: str = "sqlite:///./data/gmep.db"
    host: str = "127.0.0.1"
    port: int = 8000
    upload_dir: str = "./data/uploads"
    max_upload_size_mb: int = 50
    max_pdf_pages: int = 300
    low_text_char_threshold: int = 30
    parser_version: str = "0.1.0"

    @property
    def sqlite_path(self) -> Path | None:
        prefix = "sqlite:///"
        if self.database_url.startswith(prefix):
            raw_path = self.database_url[len(prefix):]
            if raw_path == ":memory:":
                return None
            return Path(raw_path)
        return None


@lru_cache
def get_settings() -> Settings:
    return Settings()
