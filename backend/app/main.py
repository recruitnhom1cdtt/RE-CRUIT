import hmac
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.api import agent, feedback, jobs, pool, rubrics, runs
from app.core.checkpoint import ensure_checkpoint_tables
from app.core import tracing
from app.core.config import get_settings
from app.core.errors import register_error_handlers
from app.db.session import engine

settings = get_settings()

@asynccontextmanager
async def lifespan(_: FastAPI):
    # F28: create LangGraph checkpoint tables before any request opens a transaction.
    ensure_checkpoint_tables()
    # RAG knowledge (66 team-approved items): load automatically on a fresh install, in the background.
    import threading

    from app.rag.knowledge import ensure_ingested
    threading.Thread(target=lambda: print("[RAG]", ensure_ingested(), flush=True), daemon=True).start()
    # Events interrupted by the last restart are queued again (and checked every few minutes).
    from app.services import orchestrator
    orchestrator.load_handlers()
    orchestrator.start_watchdog()
    yield


app = FastAPI(title="RE:CRUIT API", version="0.1.0", lifespan=lifespan)

OPEN_PATHS = {"/api/health"}


@app.middleware("http")
async def access_gate(request: Request, call_next):
    """Hosted trial only: every API call must carry the shared password in `X-Access-Key`.
    Registered before CORS so that CORS headers are still added to the 401 response."""
    pw = settings.access_password
    if pw and request.method != "OPTIONS" and request.url.path.startswith("/api") and request.url.path not in OPEN_PATHS:
        given = request.headers.get("x-access-key", "")
        if not hmac.compare_digest(given.encode(), pw.encode()):
            return JSONResponse(status_code=401, content={"error": {
                "code": "access_denied", "message": "Cần mã truy cập.", "details": {}}})
    return await call_next(request)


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
app.include_router(agent.router)
app.include_router(feedback.router)
app.include_router(pool.router)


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
        "langfuse_auth": tracing.auth_status(),
        "access_required": bool(settings.access_password),
    }
