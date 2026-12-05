"""Phase 3 through the API: locked-rubric gate, per-CV isolation, PII never reaches the LLM,
HR-only identity mapping."""

import pytest
from sqlalchemy import text
from sqlalchemy.orm import sessionmaker

from app.api import runs as runs_api
from app.core.config import get_settings
from app.services.llm import set_llm
from tests.screening_helper import start_run
from tests.conftest import DATA
from tests.fakes import JD_ANALYSIS, RUBRIC_PROPOSAL, FakeLLM

HR = {"X-Role": "hr"}
HM = {"X-Role": "hiring_manager"}
SCREEN = {"judgements": [{"criterion_id": f"C0{i}", "status": "missing", "quotes": [], "rationale": "x"} for i in range(1, 7)]}
CV_STRUCT = {"experience": [{"title": "Đồ án", "kind": "course_project", "bullets": ["Viết User Story"]}], "skills": ["Excel"]}


@pytest.fixture
def env(api_client, test_engine, tmp_path, monkeypatch):
    llm = FakeLLM({"JDAnalysis": [JD_ANALYSIS], "LLMRubricProposal": [RUBRIC_PROPOSAL], "CVStructured": [CV_STRUCT],
                   "LLMScreeningOut": [SCREEN]})
    set_llm(llm)
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)
    runs_api.execution_overrides.update(llm=llm, session_factory=sessionmaker(bind=test_engine, expire_on_commit=False))
    yield api_client, llm, test_engine
    runs_api.execution_overrides.clear()
    set_llm(None)


def _rubric(client, lock: bool) -> int:
    jd = (DATA / "jd_samples" / "JD_001.docx").read_bytes()
    job = client.post("/api/jobs", headers=HR, files={"file": ("JD_001.docx", jd)}).json()
    rid = client.post(f"/api/jobs/{job['id']}/analyze", headers=HR).json()["rubric"]["id"]
    if lock:
        client.post(f"/api/rubrics/{rid}/hr-review", headers=HR)
        assert client.post(f"/api/rubrics/{rid}/approve", headers=HM).json()["status"] == "approved_locked"
    return rid


def _files(*paths):
    return [("files", (p.name, p.read_bytes())) for p in paths]


def test_run_rejected_when_rubric_not_locked(env):
    client, _, _ = env
    rid = _rubric(client, lock=False)
    r = start_run(client, headers=HR, data={"rubric_id": rid},
                    files=_files(DATA / "cv_samples" / "JD_001" / "CV_001.pdf"))
    assert r.status_code == 409 and r.json()["error"]["code"] == "rubric_not_locked"


def test_only_hr_starts_runs(env):
    client, _, _ = env
    rid = _rubric(client, lock=True)
    r = start_run(client, headers=HM, data={"rubric_id": rid}, files=_files(DATA / "cv_samples" / "JD_001" / "CV_001.pdf"))
    assert r.status_code == 403


def test_run_parses_each_cv_independently_and_keeps_pii_out(env):
    client, llm, engine = env
    rid = _rubric(client, lock=True)
    paths = [DATA / "cv_samples" / "JD_001" / "CV_001.pdf", DATA / "cv_samples" / "JD_003" / "CV_003.pdf",
             DATA / "edge_cases" / "corrupt.pdf", DATA / "edge_cases" / "scanned.pdf",
             DATA / "edge_cases" / "prompt_injection.pdf"]
    r = start_run(client, headers=HR, data={"rubric_id": rid}, files=_files(*paths))
    assert r.status_code == 200, r.text
    run_id = r.json()["id"]

    run = client.get(f"/api/runs/{run_id}", headers=HM).json()  # background task already ran in TestClient
    assert run["status"] == "completed"
    statuses = sorted(c["parse_status"] for c in run["candidates"])
    assert statuses == ["needs_ocr", "parse_failed", "parsed", "parsed", "parsed"]
    assert all(c["candidate_id"].startswith("CAND-") for c in run["candidates"])
    inj = [c for c in run["candidates"] if "injection_suspected" in c["parse_warnings"]]
    assert len(inj) == 1

    # Every parsed CV was screened and scored by Python; failed ones were not.
    for c in run["candidates"]:
        if c["parse_status"] == "parsed":
            assert c["total_score"] == 0.0 and c["must_have_flags"] == ["C01", "C02", "C03"]
        else:
            assert c["total_score"] is None
    screen_calls = [c for c in llm.calls if c["schema"] == "LLMScreeningOut"]
    assert len(screen_calls) == 3

    # Only the 3 parsed CVs reached the LLM, as written (no PII placeholders since 05/12/2026).
    cv_calls = [c for c in llm.calls if c["schema"] == "CVStructured"]
    assert len(cv_calls) == 3
    sent = "\n".join(d.content for c in cv_calls for d in c["documents"])
    assert "hoangnam.demo@example.com" in sent and "0900 111 222" in sent
    assert not any(t in sent for t in ("[NAME]", "[EMAIL]", "[PHONE]"))

    # Identity mapping (decision 19/11): both roles see names; contact details stay HR-only
    ids = client.get(f"/api/runs/{run_id}/identities", headers=HR).json()
    assert {"Phạm Hoàng Nam", "Đặng Ngọc Anh"} <= {i["full_name"] for i in ids}
    assert any(i["email"] for i in ids)
    hm_ids = client.get(f"/api/runs/{run_id}/identities", headers=HM).json()
    assert {"Phạm Hoàng Nam", "Đặng Ngọc Anh"} <= {i["full_name"] for i in hm_ids}
    assert all(i["email"] is None and i["phone"] is None for i in hm_ids)

    # Candidate detail for the Hiring Manager: name and contacts hidden on display; HR sees the CV as written
    parsed = [c for c in run["candidates"] if c["parse_status"] == "parsed"]
    for c in parsed:
        detail = client.get(f"/api/runs/{run_id}/candidates/{c['candidate_id']}", headers=HM).json()
        blob = str(detail)
        assert len(detail["assessments"]) == 6 and detail["score"]["total_score"] == 0.0
        assert "@example.com" not in blob and "Phạm Hoàng Nam" not in blob
    hr_blob = "".join(str(client.get(f"/api/runs/{run_id}/candidates/{c['candidate_id']}", headers=HR).json())
                      for c in parsed)
    assert "@example.com" in hr_blob

    with engine.connect() as conn:
        audited = conn.execute(text("SELECT count(*) FROM audit_events WHERE action='pii_mapping_viewed' AND entity_type='screening_run' AND entity_id=:r"),
                               {"r": str(run_id)}).scalar()
    assert audited == 2  # one audit row per identity view (HR + Hiring Manager above)


def test_too_many_files_rejected(env):
    client, _, _ = env
    rid = _rubric(client, lock=True)
    cv = DATA / "cv_samples" / "JD_001" / "CV_001.pdf"
    r = start_run(client, headers=HR, data={"rubric_id": rid}, files=_files(*([cv] * 11)))
    assert r.status_code == 400 and r.json()["error"]["code"] == "too_many_files"


class QuotaLLM(FakeLLM):
    def generate(self, schema, *a, **kw):
        if schema.__name__ == "LLMScreeningOut":
            from app.services.llm import LLMError
            raise LLMError("llm_quota_exceeded", "Đã hết quota Gemini API (giới hạn lượt gọi).")
        return super().generate(schema, *a, **kw)


def test_screening_failure_is_visible_not_hidden(env):
    client, _, engine = env
    rid = _rubric(client, lock=True)
    quota = QuotaLLM({"CVStructured": [CV_STRUCT]})
    runs_api.execution_overrides["llm"] = quota
    r = start_run(client, headers=HR, data={"rubric_id": rid},
                    files=_files(DATA / "cv_samples" / "JD_001" / "CV_001.pdf"))
    run = client.get(f"/api/runs/{r.json()['id']}", headers=HR).json()
    c = run["candidates"][0]
    assert c["parse_status"] == "parsed" and c["total_score"] is None
    assert "quota" in c["screening_error"]
    assert run["error_message"] and "chưa chấm điểm được" in run["error_message"]


def test_results_radar_and_questions_endpoints(env):
    client, llm, _ = env
    rid = _rubric(client, lock=True)
    llm.responses["LLMScreeningOut"] = [{"judgements": [
        {"criterion_id": "C01", "status": "supported", "quotes": [{"quote": "18 User Story"}], "rationale": "x"},
        *[{"criterion_id": f"C0{i}", "status": "missing", "quotes": [], "rationale": "x"} for i in range(2, 7)]]}]
    llm.responses["LLMVerifyOut"] = [{"verdicts": [{"item_id": "C01#0", "support": "supports", "reason": "ok"}]}]
    llm.responses["LLMQuestionsOut"] = [{"candidates": [{"candidate_id": "PLACEHOLDER", "questions": []}]}]
    paths = [DATA / "cv_samples" / "JD_001" / "CV_001.pdf", DATA / "cv_samples" / "JD_001" / "CV_002.pdf"]
    run_id = start_run(client, headers=HR, data={"rubric_id": rid}, files=_files(*paths)).json()["id"]

    res = client.get(f"/api/runs/{run_id}/results", headers=HM).json()
    assert len(res["rows"]) == 2 and res["rows"][0]["rank"] == 1
    top = res["rows"][0]
    assert top["total_score"] > 0  # CV_001 contains "18 User Story" -> C01 supported
    assert "Hiring Manager quyết định" in res["notice"]
    ids = ",".join(r["candidate_id"] for r in res["rows"])
    radar = client.get(f"/api/runs/{run_id}/radar", headers=HM, params={"ids": ids}).json()
    assert radar["axes"] == res["competency_groups"] and len(radar["series"]) == 2
    many = ",".join([res["rows"][0]["candidate_id"]] * 4)
    assert client.get(f"/api/runs/{run_id}/radar", headers=HM, params={"ids": many}).status_code == 400
    q = client.get(f"/api/runs/{run_id}/candidates/{top['candidate_id']}/questions", headers=HM).json()
    assert q == {"questions": [], "rejected": []}  # placeholder candidate id ignored by Copilot
    assert any(c["schema"] == "LLMQuestionsOut" for c in llm.calls)


def test_structure_switch_saves_llm_calls(env, monkeypatch):
    client, llm, _ = env
    monkeypatch.setattr(get_settings(), "structure_cv_enabled", False)
    rid = _rubric(client, lock=True)
    before = sum(1 for c in llm.calls if c["schema"] == "CVStructured")
    run_id = start_run(client, headers=HR, data={"rubric_id": rid},
                         files=_files(DATA / "cv_samples" / "JD_001" / "CV_001.pdf")).json()["id"]
    run = client.get(f"/api/runs/{run_id}", headers=HR).json()
    assert sum(1 for c in llm.calls if c["schema"] == "CVStructured") == before
    assert run["candidates"][0]["total_score"] is not None  # scoring still works
