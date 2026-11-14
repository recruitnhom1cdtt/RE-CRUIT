from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api import jobs, rubrics, runs
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.db.session import engine

settings = get_settings()

app = FastAPI(title="RE:CRUIT API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)
register_error_handlers(app)
app.include_router(jobs.router)
app.include_router(rubrics.router)
app.include_router(runs.router)


@app.get("/api/health")
def health() -> dict:
    db_ok, pgvector = False, None
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
            pgvector = conn.execute(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'")).scalar()
            db_ok = True
    except Exception:  # health must never raise
        db_ok = False
    return {
        "status": "ok" if db_ok else "degraded",
        "database": db_ok,
        "pgvector": pgvector,
        "gemini_configured": settings.gemini_configured,
        "gemini_model": settings.gemini_model,
        "langfuse_configured": settings.langfuse_configured,
    }
