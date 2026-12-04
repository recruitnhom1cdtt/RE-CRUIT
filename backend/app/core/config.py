"""Application configuration.

All tunable limits from PROJECT_CONTEXT §8 live here so they can be changed via env
without touching code. Secrets (Gemini / Langfuse keys) are optional at startup: the app
must boot without them (Langfuse becomes a no-op, LLM calls fail with a controlled error).
"""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, field_validator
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
    # Shared access password for the hosted trial (team + invited testers). Empty = no gate (local dev).
    # NOT real authentication: it only keeps strangers out of a demo that has no login.
    access_password: str | None = None

    database_url: str = "postgresql+psycopg://recruit:recruit@localhost:5432/recruit"
    test_database_url: str = "postgresql+psycopg://recruit:recruit@localhost:5432/recruit_test"

    # Gemini (PROJECT_CONTEXT §8: model name only via env, never hardcoded)
    gemini_api_key: str | None = None
    # Optional extra keys, comma-separated. When one key hits its daily quota the next one is used.
    gemini_api_keys: str | None = None
    gemini_model: str | None = None
    # Used when the main model answers 503 (overloaded) or keeps failing with server errors.
    gemini_fallback_model: str | None = "gemini-3.5-flash-lite"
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

    # Rediscovery (a position opens): how many pool candidates the matching agent checks automatically.
    # The rest are not "not suitable", only not checked yet: HR can ask for more from the position page.
    rediscovery_top_n: int = 5
    rediscovery_batch_max: int = 20
    # A `running` workflow event older than this whose worker is gone (restart) is retried.
    event_stuck_minutes: int = 15
    event_max_attempts: int = 3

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

    @field_validator("langfuse_public_key", "langfuse_secret_key", "langfuse_host")
    @classmethod
    def _strip_pasted(cls, v: str | None) -> str | None:
        """Keys pasted into a dashboard often carry a stray space or newline, which silently breaks
        Langfuse auth (traces are dropped with no error in the app)."""
        if v is None:
            return None
        v = v.strip().strip('"').strip("'").strip().rstrip("/")
        return v or None

    @field_validator("database_url", "test_database_url")
    @classmethod
    def _psycopg_driver(cls, v: str) -> str:
        """Hosted Postgres (Neon, Render…) hands out `postgres://` / `postgresql://` URLs; SQLAlchemy
        needs the psycopg 3 driver name. Accept the URL exactly as the provider shows it."""
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @property
    def gemini_keys(self) -> list[str]:
        """GEMINI_API_KEY first, then GEMINI_API_KEYS; blanks and duplicates dropped."""
        raw = [self.gemini_api_key or ""] + (self.gemini_api_keys or "").split(",")
        return list(dict.fromkeys(k.strip().strip('"').strip("'") for k in raw if k and k.strip()))

    @property
    def gemini_configured(self) -> bool:
        return bool(self.gemini_keys and self.gemini_model)

    @property
    def langfuse_configured(self) -> bool:
        return bool(self.langfuse_public_key and self.langfuse_secret_key)


@lru_cache
def get_settings() -> Settings:
    return Settings()
