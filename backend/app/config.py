"""Application settings loaded from environment variables via pydantic-settings."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

# Project root: .../Threadly
PROJECT_ROOT = Path(__file__).resolve().parents[2]


def _resolve_path(raw_path: str) -> Path:
    """Resolve relative paths against the repository root."""
    path = Path(raw_path)
    if path.is_absolute():
        return path
    return (PROJECT_ROOT / path).resolve()


class Settings(BaseSettings):
    """Threadly backend configuration."""

    model_config = SettingsConfigDict(
        env_file=(str(PROJECT_ROOT / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM
    LLM_PROVIDER: str = "groq"
    LLM_MODEL: str = "openai/gpt-oss-120b"
    LLM_FAST_MODEL: str = "openai/gpt-oss-20b"
    GROQ_API_KEY: str = ""

    # Optional fallback
    FALLBACK_PROVIDER: str = ""
    FALLBACK_MODEL: str = ""
    GEMINI_API_KEY: str = ""
    OPENROUTER_API_KEY: str = ""

    # Research
    TAVILY_API_KEY: str = ""
    SEARCH_MAX_RESULTS: int = 6

    # LinkedIn
    LINKEDIN_CLIENT_ID: str = ""
    LINKEDIN_CLIENT_SECRET: str = ""
    LINKEDIN_REDIRECT_URI: str = "http://localhost:8000/api/linkedin/callback"
    LINKEDIN_API_VERSION: str = ""
    DRY_RUN: bool = True

    # App
    APP_SECRET_KEY: str = ""
    FRONTEND_ORIGIN: str = "http://localhost:3000"
    DATABASE_URL: str = "sqlite:///./data/app.db"
    CHECKPOINT_DB: str = "./data/checkpoints.db"
    UPLOAD_DIR: str = "./data/uploads"
    MAX_IMAGE_MB: int = 8

    @property
    def resolved_database_url(self) -> str:
        """Return SQLAlchemy URL with relative SQLite paths anchored to project root."""
        prefix = "sqlite:///"
        if self.DATABASE_URL.startswith(prefix):
            raw = self.DATABASE_URL[len(prefix) :]
            if raw == ":memory:":
                return self.DATABASE_URL
            db_path = _resolve_path(raw)
            db_path.parent.mkdir(parents=True, exist_ok=True)
            return f"sqlite:///{db_path.as_posix()}"
        return self.DATABASE_URL

    @property
    def resolved_checkpoint_db(self) -> Path:
        """Return absolute Path for LangGraph SQLite checkpoint database."""
        path = _resolve_path(self.CHECKPOINT_DB)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def resolved_upload_dir(self) -> Path:
        """Return absolute Path for local uploaded images."""
        path = _resolve_path(self.UPLOAD_DIR)
        path.mkdir(parents=True, exist_ok=True)
        return path


@lru_cache
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
