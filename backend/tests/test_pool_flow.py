"""RE:CRUIT 2.0 end to end with a fake LLM: candidate pool, data-processing permissions, identity resolution,
matching, evaluation, stale results, rediscovery, feedback and contacts (business rules BR04–BR19)."""

import docx
import pytest
from sqlalchemy import select, text
from sqlalchemy.orm import sessionmaker

from app.api import runs as runs_api
from app.core.config import get_settings
from app.db.models import Candidate, CandidateScoreRecord, WorkflowEvent
from app.services import orchestrator
from app.services.llm import set_llm
from tests.conftest import DATA
from tests.fakes import JD_ANALYSIS, RUBRIC_PROPOSAL, FakeLLM
from tests.test_runs_api import CV_STRUCT, SCREEN

HR = {"X-Role": "hr"}
HM = {"X-Role": "hiring_manager"}
QUOTE = "Viết User Story và vẽ BPMN cho đồ án quản lý nhân sự"
BODY = [QUOTE, "Kỹ năng: Excel, Draw.io, Figma, SQL cơ bản, giao tiếp tốt, làm việc nhóm.",
        "Học vấn: Sinh viên năm cuối ngành Hệ thống thông tin quản lý, Đại học Kinh tế.",
        "Hoạt động: Trưởng ban truyền thông câu lạc bộ, tổ chức ngày hội việc làm cho 500 sinh viên.",
        "Dự án: Phân tích yêu cầu và thiết kế ERD cho hệ thống quản lý thư viện, viết tài liệu đặc tả chức năng."]
GRANT = {"permission_status": "granted", "permission_scope": "current_openings", "permission_method": "Email trả lời"}


def _cv(tmp_path, name: str, email: str, phone: str, extra: str = "") -> tuple[str, bytes]:
    d = docx.Document()
    d.add_paragraph(f"Họ và tên: {name}")
    d.add_paragraph(f"Email: {email}")
    d.add_paragraph(f"Điện thoại: {phone}")
    for line in BODY + ([extra] if extra else []):
        d.add_paragraph(line)
    path = tmp_path / f"{abs(hash((name, email, phone, extra)))}.docx"
    d.save(path)
    return path.name, path.read_bytes()


def _route(job_id: int, fit: str = "good") -> dict:
    return {"matches": [{"job_id": job_id, "fit": fit, "reason": "Có kinh nghiệm BA từ đồ án",
                         "quotes": [{"segment_id": "", "quote": QUOTE}]}], "summary": "BA"}


@pytest.fixture
def env(api_client, test_engine, tmp_path, monkeypatch):
    llm = FakeLLM({"JDAnalysis": [JD_ANALYSIS], "LLMRubricProposal": [RUBRIC_PROPOSAL], "CVStructured": [CV_STRUCT],
                   "LLMScreeningOut": [SCREEN], "RouteDecision": [{"matches": [], "summary": ""}]})
    set_llm(llm)
    monkeypatch.setattr(get_settings(), "upload_dir", tmp_path)
    factory = sessionmaker(bind=test_engine, expire_on_commit=False)
    with factory() as db:  # positions left open by other tests would crowd the matching shortlist
        db.execute(text("UPDATE jobs SET status = 'closed' WHERE status = 'open'"))
        db.commit()
    orchestrator.overrides.update(llm=llm, session_factory=factory)
    runs_api.execution_overrides.update(llm=llm, session_factory=factory)
    yield api_client, llm, factory, tmp_path
    runs_api.execution_overrides.clear()
    set_llm(None)


def _open_job(client) -> int:
    jd = (DATA / "jd_samples" / "JD_001.docx").read_bytes()
    job = client.post("/api/jobs", headers=HR, files={"file": ("JD_001.docx", jd)}).json()
    assert job["status"] == "draft"
    client.post(f"/api/jobs/{job['id']}/analyze", headers=HR)
    assert client.post(f"/api/jobs/{job['id']}/submit-approval", headers=HR).json()["status"] == "pending_approval"
    assert client.post(f"/api/jobs/{job['id']}/approve", headers=HM).json()["status"] == "open"
    return job["id"]


def _upload(client, files, **form):
    r = client.post("/api/candidates/upload", headers=HR, files=[("files", f) for f in files], data=form)
    assert r.status_code == 200, r.text
    return r.json()


def test_upload_is_not_consent_and_granting_permission_starts_matching(env):
    client, llm, factory, tmp = env
    job_id = _open_job(client)
    llm.responses["RouteDecision"] = [_route(job_id)]
    n_calls = len(llm.calls)

    cv = _cv(tmp, "Trần Thị Mẫu", "mau.tran@example.com", "0912 345 678")
    out = _upload(client, [cv], source="Ngày hội việc làm")
    pc = out[0]["pool_candidate_id"]
    detail = client.get(f"/api/candidates/{pc}", headers=HR).json()
    assert detail["permission"] == "pending" and detail["cv_status"] == "pending_permission"  # BR05
    assert detail["matches"] == [] and len(llm.calls) == n_calls  # nothing reached the LLM without consent (BR04)
    assert detail["full_name"] == "Trần Thị Mẫu" and detail["email"] == "mau.tran@example.com"
    assert client.get(f"/api/candidates/{pc}", headers=HM).json()["email"] is None  # contact data is HR only

    # Granting requires a scope and a method.
    r = client.post(f"/api/candidates/{pc}/permissions", headers=HR, json={"status": "granted", "scope": "current_openings"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "method_required"
    r = client.post(f"/api/candidates/{pc}/permissions", headers=HR,
                    json={"status": "granted", "scope": "current_openings", "method": "Email trả lời"})
    assert r.status_code == 200
    detail = r.json()
    assert detail["cv_status"] == "completed" and detail["profile_versions"][0]["source_version_id"] == detail["cv_versions"][0]["id"]
    m = detail["matches"][0]
    assert m["job_id"] == job_id and m["status"] == "evaluated" and m["fit"] == "good" and m["cv_version"] == 1
    assert m["evaluation"]["total_score"] is not None  # computed by Python from the evidence
    # The LLM saw redacted text only.
    sent = " ".join(d.content for c in llm.calls for d in c["documents"])
    assert "mau.tran@example.com" not in sent and "0912 345 678" not in sent

    with factory() as db:
        ev = db.get(Candidate, m["evaluation"]["id"])
        assert ev.pool_candidate_id == pc and ev.cv_version_id == m["cv_version_id"] and ev.match_id == m["id"]  # BR12
        types = {e.type for e in db.execute(select(WorkflowEvent)).scalars()}
    assert {"cv_uploaded", "permission_granted", "candidate_profile_created", "matching_completed",
            "evaluation_completed", "job_approved"} <= types

    # Same file again: no duplicate candidate.
    again = _upload(client, [cv])
    assert again[0]["status"] == "duplicate" and again[0]["pool_candidate_id"] == pc


def test_new_cv_of_same_person_is_a_new_version_and_old_results_go_stale(env):
    client, llm, factory, tmp = env
    job_id = _open_job(client)
    llm.responses["RouteDecision"] = [_route(job_id)]
    pc = _upload(client, [_cv(tmp, "Lê Văn Bản", "ban.le@example.com", "0987 654 321")], **GRANT)[0]["pool_candidate_id"]
    first = client.get(f"/api/candidates/{pc}", headers=HR).json()["matches"][0]["evaluation"]["id"]

    # Strong signal (email AND phone): attached to the same person as version 2 (BR10), never overwritten.
    out = _upload(client, [_cv(tmp, "Lê Văn Bản", "ban.le@example.com", "0987 654 321", extra="Chứng chỉ IIBA ECBA 2026")], **GRANT)
    detail = client.get(f"/api/candidates/{pc}", headers=HR).json()
    assert out[0]["pool_candidate_id"] != pc  # provisional record, merged into the existing person
    assert [v["version"] for v in detail["cv_versions"]] == [2, 1]
    m = detail["matches"][0]
    assert m["cv_version"] == 2 and m["status"] == "evaluated" and m["evaluation"]["id"] != first
    with factory() as db:
        assert db.get(Candidate, first).stale is True  # old result kept, marked stale (BR13)


def test_partial_identity_match_waits_for_hr_and_name_alone_never_merges(env):
    client, llm, factory, tmp = env
    _open_job(client)
    a = _upload(client, [_cv(tmp, "Phạm Thu Hà", "ha.pham@example.com", "0901 111 222")])[0]["pool_candidate_id"]
    b = _upload(client, [_cv(tmp, "Phạm Thu Hà", "ha.pham@example.com", "0933 999 888")])[0]["pool_candidate_id"]
    detail = client.get(f"/api/candidates/{b}", headers=HR).json()
    assert detail["status"] == "needs_review" and detail["identity_matches"][0]["existing"]["id"] == a
    assert set(detail["identity_matches"][0]["signals"]) == {"email", "name"}

    pending = client.get("/api/candidates/identity-matches", headers=HR).json()
    r = client.post(f"/api/candidates/identity-matches/{pending[0]['id']}", headers=HR, json={"same_person": False})
    assert r.json() == {"status": "rejected", "pool_candidate_id": b}
    assert client.get(f"/api/candidates/{b}", headers=HR).json()["status"] == "active"

    # Same name only: two different people, no review needed.
    c = _upload(client, [_cv(tmp, "Phạm Thu Hà", "khac@example.com", "0977 000 111")])[0]["pool_candidate_id"]
    detail = client.get(f"/api/candidates/{c}", headers=HR).json()
    assert detail["status"] != "needs_review" and detail["identity_matches"] == []


def test_revoked_permission_stops_matching_and_contact(env):
    client, llm, factory, tmp = env
    job_id = _open_job(client)
    llm.responses["RouteDecision"] = [_route(job_id, fit="partial")]
    pc = _upload(client, [_cv(tmp, "Đỗ Minh Khoa", "khoa.do@example.com", "0911 222 333")], **GRANT)[0]["pool_candidate_id"]
    m = client.get(f"/api/candidates/{pc}", headers=HR).json()["matches"][0]
    assert m["status"] == "needs_hr_review" and m["evaluation"] is None  # partial fit waits for HR

    r = client.post(f"/api/candidates/{pc}/permissions", headers=HR, json={"status": "revoked", "evidence": "Ứng viên yêu cầu"})
    assert r.json()["status"] == "restricted" and r.json()["matches"][0]["status"] == "stale"
    r = client.post(f"/api/matches/{m['id']}/evaluate", headers=HR)
    assert r.status_code == 409 and r.json()["error"]["code"] == "permission_required"
    r = client.post(f"/api/candidates/{pc}/contacts", headers=HR, json={"status": "contacted", "job_id": job_id})
    assert r.status_code == 409 and r.json()["error"]["code"] == "contact_restricted"


def test_rediscovery_only_for_talent_pool_and_new_rubric_marks_results_stale(env):
    client, llm, factory, tmp = env
    first_job = _open_job(client)
    llm.responses["RouteDecision"] = [_route(first_job)]
    keep = _upload(client, [_cv(tmp, "Vũ Hoài An", "an.vu@example.com", "0922 333 444")],
                   permission_status="granted", permission_scope="talent_pool", permission_method="Biểu mẫu")[0]["pool_candidate_id"]
    only_now = _upload(client, [_cv(tmp, "Ngô Gia Bảo", "bao.ngo@example.com", "0944 555 666")], **GRANT)[0]["pool_candidate_id"]

    # A position opened later: only the candidate who agreed to future positions is looked at again (BR16).
    jd = (DATA / "jd_samples" / "JD_001.docx").read_bytes()
    job2 = client.post("/api/jobs", headers=HR, files={"file": ("JD_001b.docx", jd)}).json()["id"]
    client.post(f"/api/jobs/{job2}/analyze", headers=HR)
    client.post(f"/api/jobs/{job2}/submit-approval", headers=HR)
    llm.responses["RouteDecision"] = [_route(job2)]
    client.post(f"/api/jobs/{job2}/approve", headers=HM)
    matches = client.get(f"/api/jobs/{job2}/matches", headers=HR).json()
    assert [m["pool_candidate_id"] for m in matches] == [keep] and matches[0]["origin"] == "rediscovery"

    # A new rubric version for the first position: earlier results are kept but marked stale (BR13), and the
    # candidates whose permission covers this position are evaluated again on the new version.
    old = {m["pool_candidate_id"]: m["evaluation"]["id"] for m in client.get(f"/api/jobs/{first_job}/matches", headers=HR).json()}
    client.post(f"/api/jobs/{first_job}/new-rubric-version", headers=HR)
    client.post(f"/api/jobs/{first_job}/submit-approval", headers=HR)
    llm.responses["RouteDecision"] = [_route(first_job)]
    client.post(f"/api/jobs/{first_job}/approve", headers=HM)
    now = {m["pool_candidate_id"]: m for m in client.get(f"/api/jobs/{first_job}/matches", headers=HR).json()}
    assert {now[keep]["rubric_version"], now[only_now]["rubric_version"]} == {2}
    assert now[keep]["status"] == "evaluated" and now[keep]["evaluation"]["id"] != old[keep]
    with factory() as db:
        assert db.get(Candidate, old[keep]).stale and db.get(Candidate, old[only_now]).stale


def test_feedback_never_changes_the_score_and_contacts_are_recorded(env):
    client, llm, factory, tmp = env
    job_id = _open_job(client)
    llm.responses["RouteDecision"] = [_route(job_id)]
    pc = _upload(client, [_cv(tmp, "Hồ Ngọc Lan", "lan.ho@example.com", "0955 666 777")], **GRANT)[0]["pool_candidate_id"]
    ev = client.get(f"/api/candidates/{pc}", headers=HR).json()["matches"][0]["evaluation"]
    with factory() as db:
        before = db.get(CandidateScoreRecord, (ev["run_id"], ev["id"])).total_score

    r = client.post(f"/api/evaluations/{ev['id']}/feedback", headers=HR, json={"agree": False})
    assert r.status_code == 400 and r.json()["error"]["code"] == "reason_category_required"
    r = client.post(f"/api/evaluations/{ev['id']}/feedback", headers=HR,
                    json={"agree": False, "reason_category": "wrong_evidence"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "reason_required"
    r = client.post(f"/api/evaluations/{ev['id']}/feedback", headers=HM,
                    json={"agree": False, "reason_category": "unreasonable_assessment", "reason": "Thiếu kinh nghiệm thực tế"})
    assert r.status_code == 200 and r.json()["reason_category_label"] == "Đánh giá chưa hợp lý"
    assert r.json()["cv_version"] == 1 and r.json()["rubric_version"] == 1  # traceable to the versions judged
    fb = client.get("/api/dashboard", headers=HR).json()["feedback"]
    assert fb["disagree"] >= 1 and any(c["category"] == "unreasonable_assessment" for c in fb["by_category"])
    with factory() as db:
        assert db.get(CandidateScoreRecord, (ev["run_id"], ev["id"])).total_score == before  # BR18

    assert client.post(f"/api/candidates/{pc}/contacts", headers=HM, json={"status": "contacted"}).status_code == 403
    r = client.post(f"/api/candidates/{pc}/contacts", headers=HR,
                    json={"status": "interested", "job_id": job_id, "channel": "Điện thoại", "summary": "Hẹn phỏng vấn"})
    assert r.status_code == 200 and r.json()["status_label"] == "Quan tâm"
    rows = client.get("/api/contacts", headers=HR).json()
    assert any(c["pool_candidate_id"] == pc and c["status"] == "interested" for c in rows)


def test_failed_event_is_visible_and_can_be_retried(env):
    client, llm, factory, tmp = env
    with factory() as db:
        ev = WorkflowEvent(type="matching_requested", entity_type="pool_candidate", entity_id="999999", payload={},
                           idempotency_key="test:fail", status="failed", attempts=1, result={}, error="lỗi thử")
        db.add(ev)
        db.commit()
        eid = ev.id
    assert client.get("/api/workflows/events?status=failed", headers=HR).json()[0]["id"] == eid
    r = client.post(f"/api/workflows/events/{eid}/retry", headers=HR)
    assert r.status_code == 200
    assert client.post(f"/api/workflows/events/{eid}/retry", headers=HR).status_code == 409  # only failed events
    with factory() as db:
        assert db.get(WorkflowEvent, eid).status == "done"  # unknown candidate: matching reports not_ready
    assert client.get("/api/matches", headers=HM).status_code == 200



def test_upload_checks_real_file_content(env):
    client, llm, factory, tmp = env
    out = _upload(client, [("fake.pdf", b"not a pdf at all"), ("fake.docx", b"PK broken zip")])
    assert [o["status"] for o in out] == ["rejected", "rejected"]
    assert "không phải PDF" in out[0]["message"]


def test_pool_filters_and_paging(env):
    client, llm, factory, tmp = env
    _open_job(client)
    a = _upload(client, [_cv(tmp, "Mai Lọc Một", "loc1@example.com", "0961 000 001")], **GRANT)[0]["pool_candidate_id"]
    b = _upload(client, [_cv(tmp, "Mai Lọc Hai", "loc2@example.com", "0961 000 002")])[0]["pool_candidate_id"]
    page = client.get("/api/candidates?page_size=1", headers=HR).json()
    assert page["total"] >= 2 and len(page["items"]) == 1 and page["page"] == 1
    skill = CV_STRUCT["skills"][0]
    ids = [c["id"] for c in client.get(f"/api/candidates?skill={skill}&page_size=100", headers=HR).json()["items"]]
    assert a in ids and b not in ids  # b is not normalized yet (no consent): no skills to match
    none = client.get("/api/candidates?education=khong-co-truong-nay", headers=HR).json()
    assert none["total"] == 0


def test_hr_corrects_profile_with_history_and_conflicts_are_flagged(env):
    client, llm, factory, tmp = env
    job_id = _open_job(client)
    llm.responses["RouteDecision"] = [_route(job_id)]
    pc = _upload(client, [_cv(tmp, "Trịnh Sửa Hồ", "sua@example.com", "0962 000 003")], **GRANT)[0]["pool_candidate_id"]
    d = client.get(f"/api/candidates/{pc}", headers=HR).json()
    old = d["profile_versions"][0]
    new = {**old["structured"], "skills": old["structured"]["skills"] + ["Power BI"]}
    r = client.post(f"/api/candidates/{pc}/profile", headers=HR, json={"structured": new, "note": ""})
    assert r.status_code == 422  # a reason is required
    r = client.post(f"/api/candidates/{pc}/profile", headers=HR, json={"structured": new, "note": "AI bỏ sót Power BI"})
    assert r.status_code == 200, r.text
    d = r.json()
    top = d["profile_versions"][0]
    assert top["version"] == old["version"] + 1 and top["created_by"] == "hr" and top["note"] == "AI bỏ sót Power BI"
    assert "Power BI" in top["structured"]["skills"] and d["profile_versions"][1]["id"] == old["id"]  # history kept
    assert d["matches"][0]["status"] == "stale"  # results on the old data are kept, marked for re-evaluation
    assert client.post(f"/api/candidates/{pc}/profile", headers=HM, json={"structured": new, "note": "x y z"}).status_code == 403

    from app.services.pool import profile_conflicts
    c = profile_conflicts({"skills": ["SQL", "Excel"], "experience": [{"title": "BA", "organization": "ABC"}]},
                          {"skills": ["sql"], "experience": []})
    assert c == {"skills": ["Excel"], "experience": ["BA · ABC"]}
    assert profile_conflicts({"skills": ["SQL"]}, {"skills": ["SQL", "Excel"]}) is None
