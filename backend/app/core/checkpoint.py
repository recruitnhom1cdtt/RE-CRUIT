"""LangGraph checkpointer selection (Tracker F28).

CHECKPOINTER=postgres (default): workflow state is persisted in PostgreSQL, so a thread paused
at the HITL rubric-approval interrupt survives a backend restart and can be resumed.
CHECKPOINTER=memory: in-process only (fallback).
The rubric status itself always lives in the `rubrics` table and is re-checked by
`screening_gate`, independent of the checkpointer (PROJECT_CONTEXT §8).

IMPORTANT: PostgresSaver.setup() uses CREATE INDEX CONCURRENTLY, which waits for every other open
transaction in the database. It must therefore run once at startup (`ensure_checkpoint_tables`),
never inside a request that already holds an open transaction — that would wait forever.
"""

from collections.abc import Iterator
from contextlib import contextmanager

from langgraph.checkpoint.memory import MemorySaver

from app.core.config import get_settings

_setup_done: set[str] = set()


def _conninfo(url: str) -> str:
    # SQLAlchemy URL -> libpq URL
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def ensure_checkpoint_tables(database_url: str | None = None) -> bool:
    """Create checkpoint tables (idempotent). Call at startup / after migrations. Returns False on failure."""
    settings = get_settings()
    if settings.checkpointer != "postgres":
        return True
    from langgraph.checkpoint.postgres import PostgresSaver

    url = _conninfo(database_url or settings.database_url)
    try:
        with PostgresSaver.from_conn_string(url) as saver:
            saver.setup()
        _setup_done.add(url)
        return True
    except Exception:
        return False


@contextmanager
def checkpointer(database_url: str | None = None) -> Iterator[object]:
    settings = get_settings()
    if settings.checkpointer != "postgres":
        yield MemorySaver()
        return
    from langgraph.checkpoint.postgres import PostgresSaver

    url = _conninfo(database_url or settings.database_url)
    if url not in _setup_done:
        # Startup setup failed (e.g. DB was down): degrade to in-memory instead of risking a hang.
        yield MemorySaver()
        return
    with PostgresSaver.from_conn_string(url) as saver:
        yield saver
