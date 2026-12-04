from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import sessionmaker

from app.core.config import get_settings

BACKEND = Path(__file__).resolve().parents[1]
DATA = BACKEND.parent / "data"
TEST_URL = get_settings().test_database_url


@pytest.fixture(scope="session")
def test_engine():
    eng = create_engine(TEST_URL)
    try:
        eng.connect().close()
    except OperationalError:
        pytest.skip("test database not reachable")
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    cfg.set_main_option("sqlalchemy.url", TEST_URL.replace("%", "%%"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    from app.core.checkpoint import ensure_checkpoint_tables
    assert ensure_checkpoint_tables(TEST_URL)
    yield eng
    eng.dispose()


@pytest.fixture
def api_client(test_engine):
    """FastAPI TestClient bound to the test database."""
    from fastapi.testclient import TestClient

    from app.db.session import get_db
    from app.main import app

    TestSession = sessionmaker(bind=test_engine, autoflush=False, expire_on_commit=False)

    def _db():
        db = TestSession()
        try:
            yield db
        finally:
            db.close()

    from app.rag import knowledge

    from app.services import orchestrator

    app.dependency_overrides[get_db] = _db
    knowledge.configure(session_factory=TestSession)
    orchestrator.overrides["session_factory"] = TestSession
    yield TestClient(app)
    app.dependency_overrides.clear()
    knowledge.configure()


@pytest.fixture(autouse=True)
def _no_real_langfuse():
    """Tests must never send traces to the real Langfuse project (keys may exist in .env)."""
    from app.core import tracing

    tracing._client_ready, tracing._client = True, None
    yield
    tracing._client_ready, tracing._client = True, None


@pytest.fixture(autouse=True)
def _no_real_embedder():
    """Background agents run synchronously in tests and never call the real embedding API."""
    from app.services import orchestrator

    orchestrator.overrides.clear()
    orchestrator.overrides.update({"sync": True, "embedder": None})
    yield
    orchestrator.overrides.clear()
