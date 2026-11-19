"""Checklist gaps closed on 19/11/2026: human decisions, position info, retry of unscored CVs, thin-CV warning."""

from sqlalchemy import text

from app.agents.nodes.cv_parsing import process_cv
from app.schemas.common import ParseWarning
from tests.conftest import DATA
from tests.test_runs_api import HM, HR, _files, _rubric, env  # noqa: F401  (fixture re-export)


def _run(client, *paths):
    rid = _rubric(client, lock=True)
    r = client.post("/api/runs", headers=HR, data={"rubric_id": rid}, files=_files(*paths))
    assert r.status_code == 200, r.text
    return r.json()["id"], rid


def test_human_decision_set_changed_cleared_and_audited(env):  # noqa: F811
    client, _, engine = env
    run_id, _ = _run(client, DATA / "cv_samples" / "JD_001" / "CV_001.pdf")
    cid = client.get(f"/api/runs/{run_id}", headers=HR).json()["candidates"][0]["candidate_id"]
    url = f"/api/runs/{run_id}/candidates/{cid}/decision"

    assert client.get(f"/api/runs/{run_id}/decisions", headers=HR).json() == {}  # nothing decided automatically
    d = client.put(url, headers=HM, json={"status": "interview", "note": "Hỏi thêm về SQL"}).json()["decision"]
    assert d["status"] == "interview" and d["decided_by_role"] == "hiring_manager" and d["note"] == "Hỏi thêm về SQL"
    assert client.put(url, headers=HR, json={"status": "maybe"}).status_code == 422
    assert client.get(f"/api/runs/{run_id}/decisions", headers=HR).json()[cid]["status"] == "interview"

    job_id = client.get(f"/api/runs/{run_id}", headers=HR).json()["job_id"]
    row = client.get(f"/api/jobs/{job_id}/candidates", headers=HR).json()[0]
    assert row["decision"]["status"] == "interview"

    assert client.put(url, headers=HR, json={"status": "none"}).json()["decision"] is None
    with engine.connect() as c:
        n = c.execute(text("SELECT count(*) FROM audit_events WHERE entity_id=:c AND action LIKE 'candidate_decision:%'"), {"c": cid}).scalar()
    assert n == 2


def test_position_name_and_department(env):  # noqa: F811
    client, _, _ = env
    rid = _rubric(client, lock=False)
    job_id = client.get(f"/api/rubrics/{rid}", headers=HR).json()["job_id"]
    assert client.patch(f"/api/jobs/{job_id}", headers=HM, json={"title": "x"}).status_code == 403
    j = client.patch(f"/api/jobs/{job_id}", headers=HR, json={"title": "Thực tập sinh BA", "department": "Phòng Sản phẩm"}).json()
    assert j["display_title"] == "Thực tập sinh BA" and j["department"] == "Phòng Sản phẩm"
    j = client.patch(f"/api/jobs/{job_id}", headers=HR, json={"title": "", "department": ""}).json()
    assert j["custom_title"] is None and j["display_title"] != ""  # falls back to the extracted title


def test_retry_rescreens_only_unscored_cvs_with_stored_files(env):  # noqa: F811
    client, llm, engine = env
    run_id, rid = _run(client, DATA / "cv_samples" / "JD_001" / "CV_001.pdf", DATA / "cv_samples" / "JD_001" / "CV_002.pdf")
    assert client.post(f"/api/runs/{run_id}/retry-failed", headers=HR).json()["error"]["code"] == "nothing_to_retry"

    # Simulate a Gemini outage for one CV: it was read but has no score.
    cid = client.get(f"/api/runs/{run_id}", headers=HR).json()["candidates"][0]["candidate_id"]
    with engine.begin() as c:
        c.execute(text("DELETE FROM criterion_assessments WHERE candidate_id=:c"), {"c": cid})
        c.execute(text("DELETE FROM candidate_scores WHERE candidate_id=:c"), {"c": cid})
    assert client.post(f"/api/runs/{run_id}/retry-failed", headers=HM).status_code == 403
    new = client.post(f"/api/runs/{run_id}/retry-failed", headers=HR).json()
    assert new["id"] != run_id and new["rubric_id"] == rid
    again = client.get(f"/api/runs/{new['id']}", headers=HR).json()
    assert len(again["candidates"]) == 1 and again["candidates"][0]["total_score"] is not None


def test_thin_cv_is_flagged_for_review(tmp_path):
    import docx

    d = docx.Document()
    d.add_paragraph("Họ tên: Nguyễn Văn Thử")
    d.add_paragraph("Kỹ năng: Excel, giao tiếp tốt.")
    path = tmp_path / "thin.docx"
    d.save(path)
    out = process_cv(None, "thin.docx", path.read_bytes())
    assert ParseWarning.low_content in out.warnings and ParseWarning.needs_review in out.warnings
    for p in [DATA / "cv_samples" / "JD_001" / "CV_001.pdf", DATA / "cv_samples" / "JD_002" / "CV_003.pdf"]:  # shortest real sample
        assert ParseWarning.low_content not in process_cv(None, p.name, p.read_bytes()).warnings
