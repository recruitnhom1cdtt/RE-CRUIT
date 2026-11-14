"""F28: HITL workflow state persisted in PostgreSQL survives a 'restart' and resumes on approval."""

import pytest
from sqlalchemy.orm import sessionmaker

from app.core.checkpoint import checkpointer
from app.services import workflow
from app.services.llm import set_llm
from tests.conftest import DATA, TEST_URL
from tests.fakes import JD_ANALYSIS, RUBRIC_PROPOSAL, FakeLLM

HR = {"X-Role": "hr"}
HM = {"X-Role": "hiring_manager"}


@pytest.fixture
def client(api_client):
    set_llm(FakeLLM({"JDAnalysis": [JD_ANALYSIS], "LLMRubricProposal": [RUBRIC_PROPOSAL]}))
    yield api_client
    set_llm(None)


def _analyze(client) -> dict:
    jd = (DATA / "jd_samples" / "JD_001.docx").read_bytes()
    job = client.post("/api/jobs", headers=HR, files={"file": ("JD_001.docx", jd)}).json()
    return client.post(f"/api/jobs/{job['id']}/analyze", headers=HR).json()


def test_paused_thread_is_persisted_and_resumed_after_approval(client, test_engine):
    out = _analyze(client)
    rid, thread = out["rubric"]["id"], out["thread_id"]

    # A brand-new checkpointer connection (as after a backend restart) still sees the paused thread.
    with checkpointer(TEST_URL) as cp:
        tuples = list(cp.list({"configurable": {"thread_id": thread}}))
    assert tuples, "no checkpoint rows persisted"

    st = client.get(f"/api/rubrics/{rid}/workflow", headers=HM).json()
    assert st["persisted"] and st["next"] == ["await_rubric_approval"] and st["thread_id"] == thread

    # Resume is refused while the rubric is not locked: thread stays paused.
    with sessionmaker(bind=test_engine)() as db:
        assert workflow.resume_after_approval(db, rid) == {"resumed": False, "reason": "rubric_not_locked"}
    assert client.get(f"/api/rubrics/{rid}/workflow", headers=HM).json()["next"] == ["await_rubric_approval"]

    client.post(f"/api/rubrics/{rid}/hr-review", headers=HR)
    r = client.post(f"/api/rubrics/{rid}/approve", headers=HM).json()
    assert r["status"] == "approved_locked"
    assert r["workflow"]["resumed"] is True and r["workflow"]["gate"] == "approved_locked"
    assert r["workflow"]["stop_reason"] is None

    st = client.get(f"/api/rubrics/{rid}/workflow", headers=HM).json()
    assert st["next"] == [] and st["gate_result"] == "approved_locked"


def test_memory_checkpointer_fallback(monkeypatch):
    from langgraph.checkpoint.memory import MemorySaver

    from app.core.config import get_settings
    monkeypatch.setattr(get_settings(), "checkpointer", "memory")
    with checkpointer() as cp:
        assert isinstance(cp, MemorySaver)
