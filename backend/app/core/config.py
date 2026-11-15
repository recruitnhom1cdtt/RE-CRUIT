"""Application configuration.

All tunable limits from PROJECT_CONTEXT §8 live here so they can be changed via env
without touching code. Secrets (Gemini / Langfuse keys) are optional at startup: the app
must boot without them (Langfuse becomes a no-op, LLM calls fail with a controlled error).
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BACKEND_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    cors_origins: list[str] = ["http://localhost:3000"]

    database_url: str = "postgresql+psycopg://recruit:recruit@localhost:5432/recruit"
    test_database_url: str = "postgresql+psycopg://recruit:recruit@localhost:5432/recruit_test"

    # Gemini (PROJECT_CONTEXT §8: model name only via env, never hardcoded)
    gemini_api_key: str | None = None
    gemini_model: str | None = None
    gemini_embedding_model: str | None = None
    embedding_dim: int = 768
    llm_temperature: float = Field(default=0.1, ge=0.0, le=0.2)
    llm_timeout_seconds: int = 90

    # Langfuse (optional)
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_host: str | None = None

    # File limits (PROJECT_CONTEXT §8)
    upload_dir: Path = BACKEND_DIR / "storage" / "uploads"
    max_upload_mb: int = 10
    max_cv_pages: int = 10
    max_cvs_per_run: int = 10

    # Retry limits (PROJECT_CONTEXT §7.3, §7.8)
    evidence_max_retry: int = 2
    schema_max_retry: int = 2
    # Waits on per-minute Gemini 429s (free tier) before giving up; daily quota is never waited on
    rate_limit_max_waits: int = 3

    # Evidence limits (PROJECT_CONTEXT §8)
    max_quotes_per_criterion: int = 3
    max_quote_chars: int = 300

    # Agent 2 LLM structuring (education/experience/skills view). Not used for scoring, so it can be
    # switched off to save API quota (saves one Gemini call per CV).
    structure_cv_enabled: bool = True

    # LangGraph checkpointer: "postgres" (F28, persists HITL state) or "memory"
    checkpointer: str = "postgres"

    # Concurrency for per-CV branches
    max_parallel_cvs: int = 3

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_model)

    @property
    def langfuse_configured(self) -> bool:
        return bool(self.langfuse_public_key and self.langfuse_secret_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
