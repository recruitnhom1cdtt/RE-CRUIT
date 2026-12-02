"""Intake agent: CVs without a position. The policy decides (not the model): clear fit -> screened on its own
against the locked rubric; unclear -> waits for HR; no fit -> talent pool; same file -> not screened twice;
a newly locked position is matched against the pool without screening anyone."""

import pytest
from sqlalchemy.orm import sessionmaker

from app.agents.nodes.cv_parsing import process_cv
from app.core.config import get_settings
from app.db.models import InboxItem
from app.services import intake, routing
from app.services.llm import set_llm
from tests.conftest import DATA
from tests.fakes import JD_ANALYSIS, RUBRIC_PROPOSAL, FakeLLM

HR = {"X-Role": "hr"}
HM = {"X-Role": "hiring_manager"}
CV = DATA / "cv_samples" / "JD_001" / "CV_001.pdf"
CV2 = DATA / "cv_samples" / "JD_001" / "CV_002.pdf"
SCREEN = {"judgements": [{"criterion_id": f"C0{i}", "status": "missing", "quotes": [], "rationale": "x"} for i in range(1, 7)]}
CV_STRUCT = {"experience": [], "skills": ["Excel"]}


# ---------------------------------------------------------------- policy (pure)
def _m(job_id, fit):
    return {"job_id": job_id, "rubric_id": job_id * 10, "title": f"Vị trí {job_id}", "fit": fit, "reason": "x", "quotes": []}


@pytest.mark.parametrize("autonomy,injection,matches,error,status,targets", [
    ("auto", False, [_m(1, "good"), _m(2, "good"), _m(3, "good")], None, "screened", [1, 2]),  # at most 2
    ("auto", False, [_m(1, "partial")], None, "needs_review", []),
    ("auto", False, [], None, "talent_pool", []),
    ("auto", True, [_m(1, "good")], None, "needs_review", []),  # possible prompt injection: a human looks first
    ("suggest", False, [_m(1, "good")], None, "needs_review", []),
    ("auto", False, [], "quota", "needs_review", []),
])
def test_policy(autonomy, injection, matches, error, status, targets):
    step = intake.decide_next_step(autonomy, injection, {"matches": matches}, error)
    assert step["status"] == status and step["targets"] == targets and step["reason"]


# ---------------------------------------------------------------- end to end
@pytest.fixture
def env(api_client, test_engine, tmp_path, monkeypatch):
    from app.api import agent, runs as runs_api

    llm = FakeLLM({"JDAnalysis": [JD_ANALYSIS], "LLMRubricProposal": [RUBRIC_PROPOSAL], "CVStructured": [CV_STRUCT],
                   "LLMScreeningOut": [SCREEN], "RouteDecision": [{"matches": [], "summary": ""}]})
    set_llm(llm)
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)
    monkeypatch.setattr(routing, "TOP_K", 1000)  # other tests leave locked positions behind
    factory = sessionmaker(bind=test_engine, expire_on_commit=False)
    agent.overrides.update(llm=llm, session_factory=factory, embedder=None)
    runs_api.execution_overrides.update(llm=llm, session_factory=factory)
    yield api_client, llm, factory
    runs_api.execution_overrides.clear()
    set_llm(None)


def _locked_job(client) -> int:
    jd = (DATA / "jd_samples" / "JD_001.docx").read_bytes()
    job = client.post("/api/jobs", headers=HR, files={"file": ("JD_001.docx", jd)}).json()
    rid = client.post(f"/api/jobs/{job['id']}/analyze", headers=HR).json()["rubric"]["id"]
    client.post(f"/api/rubrics/{rid}/hr-review", headers=HR)
    client.post(f"/api/rubrics/{rid}/approve", headers=HM)
    return job["id"]


def _quote(path):
    seg = process_cv(None, path.name, path.read_bytes()).redaction.segments[3]
    return {"segment_id": seg.segment_id, "quote": seg.text[:60]}


def _upload(client, *paths, autonomy="auto"):
    r = client.post("/api/inbox", headers=HR, data={"autonomy": autonomy},
                    files=[("files", (p.name, p.read_bytes())) for p in paths])
    assert r.status_code == 200, r.text
    return r.json()["item_ids"]


def _item(client, item_id):
    return next(i for i in client.get("/api/inbox", headers=HR).json() if i["id"] == item_id)


def test_clear_fit_is_screened_by_the_agent_and_never_twice(env):
    client, llm, _ = env
    job_id = _locked_job(client)
    llm.responses["RouteDecision"] = [{"matches": [{"job_id": job_id, "fit": "good", "reason": "Có đồ án BA.",
                                                    "quotes": [_quote(CV)]}], "summary": "BA"}]
    [item_id] = _upload(client, CV)
    item = _item(client, item_id)
    assert item["status"] == "screened" and len(item["run_ids"]) == 1, item
    run = client.get(f"/api/runs/{item['run_ids'][0]}", headers=HR).json()
    assert run["job_id"] == job_id and run["status"] == "completed" and run["candidates"][0]["total_score"] is not None
    actions = {a["action"] for a in client.get("/api/agent/actions", headers=HR).json()}
    assert {"cv_batch_uploaded", "cv_screened", "screening_started"} <= actions

    # The LLM only ever saw redacted text
    sent = "\n".join(d.content for c in llm.calls if c["schema"] == "RouteDecision" for d in c["documents"])
    pii = [v for v in process_cv(None, CV.name, CV.read_bytes()).redaction.identity.values() if isinstance(v, str) and len(v) > 3]
    assert pii and not any(v in sent for v in pii)

    # Same file again: not screened a second time
    [again] = _upload(client, CV)
    assert _item(client, again)["status"] == "duplicate"


def test_unclear_fit_waits_for_hr_who_can_screen_it(env):
    client, llm, _ = env
    job_id = _locked_job(client)
    llm.responses["RouteDecision"] = [{"matches": [{"job_id": job_id, "fit": "partial", "reason": "Một phần.",
                                                    "quotes": []}], "summary": "BA"}]
    [item_id] = _upload(client, CV2)
    item = _item(client, item_id)
    assert item["status"] == "needs_review" and item["run_ids"] == [] and item["matches"][0]["job_id"] == job_id
    assert any(t["kind"] == "inbox_review" for t in client.get("/api/agent/tasks", headers=HR).json())
    assert client.post(f"/api/inbox/{item_id}/screen", headers=HM, json={"job_ids": [job_id]}).status_code == 403
    r = client.post(f"/api/inbox/{item_id}/screen", headers=HR, json={"job_ids": [job_id]})
    assert r.status_code == 200 and r.json()["status"] == "screened"
    r = client.post(f"/api/inbox/{item_id}/screen", headers=HR, json={"job_ids": [job_id]})
    assert r.status_code == 409 and r.json()["error"]["code"] == "already_screened"


def test_suggest_mode_never_screens(env):
    client, llm, _ = env
    job_id = _locked_job(client)
    llm.responses["RouteDecision"] = [{"matches": [{"job_id": job_id, "fit": "good", "reason": "x",
                                                    "quotes": [_quote(CV)]}], "summary": ""}]
    [item_id] = _upload(client, DATA / "cv_samples" / "JD_001" / "CV_003.pdf", autonomy="suggest")
    item = _item(client, item_id)
    assert item["status"] == "needs_review" and item["run_ids"] == []


def test_no_fit_goes_to_pool_and_new_position_is_suggested(env, monkeypatch):
    client, llm, factory = env
    _locked_job(client)
    llm.responses["RouteDecision"] = [{"matches": [], "summary": "Kế toán"}]
    [item_id] = _upload(client, DATA / "cv_samples" / "JD_001" / "CV_004.pdf")
    assert _item(client, item_id)["status"] == "talent_pool"

    # A new position opens; for this CV it is now the closest open position.
    new_job = _locked_job(client)
    text = "\n".join(s["text"] for s in _seg_dicts(factory, item_id))
    positions = [{"job_id": new_job, "rubric_id": 1, "title": "Vị trí mới", "profile": text[:400]},
                 {"job_id": 998, "rubric_id": 2, "title": "Khác", "profile": "Kế toán thuế hóa đơn chứng từ"}]
    monkeypatch.setattr(routing, "open_positions", lambda db: positions)
    with factory() as db:
        assert intake.rediscover(db, new_job, embedder=None) >= 1
    with factory() as db:
        item = db.get(InboxItem, item_id)
        assert new_job in item.suggested_job_ids and item.status == "talent_pool" and item.run_ids == []


def _seg_dicts(factory, item_id):
    with factory() as db:
        return db.get(InboxItem, item_id).redacted_segments


def test_inbox_is_hr_only(env):
    client, _, _ = env
    assert client.get("/api/inbox", headers=HM).status_code == 403
