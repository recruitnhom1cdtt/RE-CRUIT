"""RE:CRUIT 2.0 end to end with a fake LLM: candidate pool (no per-CV permission workflow), identity
resolution, HR-controlled selection per position (matching only after HR confirms; nothing scans the pool),
evaluation on the matched CV version, stale results and selective re-evaluation, removal from a position,
restricting a candidate, PII review, access rights, profile corrections, feedback and contacts."""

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
        # ...and so would candidates left in the pool by other tests (rediscovery looks at the top few).
        db.execute(text("UPDATE pool_candidates SET status = 'archived' WHERE status <> 'archived'"))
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


def _select(client, job_id: int, *pcs: int) -> dict:
    """HR picks candidates from the pool for the position and confirms (this is what triggers matching)."""
    r = client.post(f"/api/jobs/{job_id}/candidates", headers=HR, json={"pool_candidate_ids": list(pcs)})
    assert r.status_code == 200, r.text
    return r.json()


def test_upload_is_processed_but_matched_only_after_hr_selects(env):
    client, llm, factory, tmp = env
    job_id = _open_job(client)
    llm.responses["RouteDecision"] = [_route(job_id)]

    cv = _cv(tmp, "Trần Thị Mẫu", "mau.tran@example.com", "0912 345 678")
    out = _upload(client, [cv], source="Ngày hội việc làm")
    pc = out[0]["pool_candidate_id"]
    # The CV belongs to no position: processed into a profile, but not matched while the position is open.
    detail = client.get(f"/api/candidates/{pc}", headers=HR).json()
    assert detail["matches"] == [] and not any(c["schema"] == "RouteDecision" for c in llm.calls)
    sel = _select(client, job_id, pc)
    assert sel["added"] == 1 and sel["queued"] == 1
    detail = client.get(f"/api/candidates/{pc}", headers=HR).json()
    assert "permission" not in detail and "permissions" not in detail
    assert detail["cv_status"] == "completed" and detail["cv_versions"][0]["uploaded_by"] == "hr"
    assert detail["profile_versions"][0]["source_version_id"] == detail["cv_versions"][0]["id"]
    assert detail["full_name"] == "Trần Thị Mẫu" and detail["email"] == "mau.tran@example.com"
    assert client.get(f"/api/candidates/{pc}", headers=HM).status_code == 403  # pool detail is HR only (backend)
    m = detail["matches"][0]
    assert m["job_id"] == job_id and m["status"] == "evaluated" and m["fit"] == "good" and m["cv_version"] == 1
    assert m["origin"] == "hr_selected" and m["selection_source"] == "hr_selected" and m["selected_by"] == "hr"
    assert m["matching_status"] == "matched" and m["evaluation_status"] == "evaluated"
    assert m["evaluation"]["total_score"] is not None  # computed by Python
    # The LLM saw redacted text only.
    sent = " ".join(d.content for c in llm.calls for d in c["documents"])
    assert "mau.tran@example.com" not in sent and "0912 345 678" not in sent

    with factory() as db:
        ev = db.get(Candidate, m["evaluation"]["id"])
        assert ev.pool_candidate_id == pc and ev.cv_version_id == m["cv_version_id"] and ev.match_id == m["id"]  # BR12
        types = {e.type for e in db.execute(select(WorkflowEvent)).scalars()}
    assert {"cv_uploaded", "candidate_profile_created", "candidate_selected_for_job", "matching_completed",
            "evaluation_completed", "job_approved"} <= types
    # Selecting the same candidate again does not create a second match.
    assert _select(client, job_id, pc)["skipped"][0]["reason"] == "Đã có trong vị trí."
    assert "permission_granted" not in types

    # Same file again: no duplicate candidate.
    again = _upload(client, [cv])
    assert again[0]["status"] == "duplicate" and again[0]["pool_candidate_id"] == pc
    # The old upload form fields are simply ignored; nobody is asked for a permission scope.
    assert client.post(f"/api/candidates/{pc}/permissions", headers=HR, json={"status": "granted"}).status_code in (404, 405)


def test_evaluation_uses_the_cv_version_stored_on_the_match(env):
    client, llm, factory, tmp = env
    job_id = _open_job(client)
    llm.responses["RouteDecision"] = [_route(job_id, fit="partial")]
    pc = _upload(client, [_cv(tmp, "Lý Đúng Bản", "dungban@example.com", "0963 000 004")])[0]["pool_candidate_id"]
    _select(client, job_id, pc)
    m = client.get(f"/api/candidates/{pc}", headers=HR).json()["matches"][0]
    assert m["status"] == "needs_hr_review" and m["cv_version"] == 1
    r = client.post(f"/api/matches/{m['id']}/evaluate", headers=HR)
    assert r.status_code == 200
    m = client.get(f"/api/candidates/{pc}", headers=HR).json()["matches"][0]
    with factory() as db:
        ev = db.get(Candidate, m["evaluation"]["id"])
        assert ev.cv_version_id == m["cv_version_id"]


def test_new_cv_of_same_person_is_a_new_version_and_old_results_go_stale(env):
    client, llm, factory, tmp = env
    job_id = _open_job(client)
    llm.responses["RouteDecision"] = [_route(job_id)]
    pc = _upload(client, [_cv(tmp, "Lê Văn Bản", "ban.le@example.com", "0987 654 321")])[0]["pool_candidate_id"]
    _select(client, job_id, pc)
    first = client.get(f"/api/candidates/{pc}", headers=HR).json()["matches"][0]["evaluation"]["id"]

    # Strong signal (email AND phone): attached to the same person as version 2 (BR10), never overwritten.
    out = _upload(client, [_cv(tmp, "Lê Văn Bản", "ban.le@example.com", "0987 654 321", extra="Chứng chỉ IIBA ECBA 2026")])
    detail = client.get(f"/api/candidates/{pc}", headers=HR).json()
    assert out[0]["pool_candidate_id"] != pc  # provisional record, merged into the existing person
    assert [v["version"] for v in detail["cv_versions"]] == [2, 1]
    m = detail["matches"][0]
    # Not re-run automatically: the result on CV v1 is kept and marked stale (BR13) for HR to re-evaluate.
    assert m["cv_version"] == 1 and m["status"] == "stale" and m["evaluation"]["id"] == first
    with factory() as db:
        assert db.get(Candidate, first).stale is True
    out = client.post(f"/api/jobs/{job_id}/reevaluate", headers=HR, json={"match_ids": [m["id"]]}).json()
    assert out["requested"] == 1
    m = client.get(f"/api/candidates/{pc}", headers=HR).json()["matches"][0]
    assert m["cv_version"] == 2 and m["status"] == "evaluated" and m["evaluation"]["id"] != first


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


def test_restricted_candidate_is_not_matched_evaluated_or_contacted(env):
    client, llm, factory, tmp = env
    job_id = _open_job(client)
    llm.responses["RouteDecision"] = [_route(job_id, fit="partial")]
    pc = _upload(client, [_cv(tmp, "Đỗ Minh Khoa", "khoa.do@example.com", "0911 222 333")])[0]["pool_candidate_id"]
    _select(client, job_id, pc)
    m = client.get(f"/api/candidates/{pc}", headers=HR).json()["matches"][0]
    assert m["status"] == "needs_hr_review" and m["evaluation"] is None  # partial fit waits for HR

    r = client.post(f"/api/candidates/{pc}/status", headers=HR, json={"action": "restrict"})
    assert r.status_code == 400 and r.json()["error"]["code"] == "reason_required"
    assert client.post(f"/api/candidates/{pc}/status", headers=HM, json={"action": "restrict", "reason": "x y z"}).status_code == 403
    r = client.post(f"/api/candidates/{pc}/status", headers=HR, json={"action": "restrict", "reason": "Ứng viên yêu cầu ngừng xử lý"})
    d = r.json()
    assert d["status"] == "restricted" and d["restricted_reason"] == "Ứng viên yêu cầu ngừng xử lý"
    assert d["matches"][0]["status"] == "stale" and any(h["action"] == "candidate_restrict" for h in d["history"])
    r = client.post(f"/api/matches/{m['id']}/evaluate", headers=HR)
    assert r.status_code == 409 and r.json()["error"]["code"] == "candidate_restricted"
    assert client.post(f"/api/candidates/{pc}/matching", headers=HR).status_code == 409
    r = client.post(f"/api/candidates/{pc}/contacts", headers=HR, json={"status": "contacted", "job_id": job_id})
    assert r.status_code == 409 and r.json()["error"]["code"] == "contact_restricted"
    # Restricted candidates cannot be selected or matched.
    assert _select(client, job_id, pc)["skipped"][0]["pool_candidate_id"] == pc
    from app.services import matching
    with factory() as db:
        assert matching.allowed_jobs(db, pc) == []

    r = client.post(f"/api/candidates/{pc}/status", headers=HR, json={"action": "reactivate"})
    assert r.json()["status"] == "active" and r.json()["restricted_reason"] is None


def test_job_approval_never_scans_the_pool_and_a_new_rubric_marks_results_stale(env):
    client, llm, factory, tmp = env
    first_job = _open_job(client)
    llm.responses["RouteDecision"] = [_route(first_job)]
    keep = _upload(client, [_cv(tmp, "Vũ Hoài An", "an.vu@example.com", "0922 333 444")])[0]["pool_candidate_id"]
    only_now = _upload(client, [_cv(tmp, "Ngô Gia Bảo", "bao.ngo@example.com", "0944 555 666")])[0]["pool_candidate_id"]
    archived = _upload(client, [_cv(tmp, "Lưu Trữ Cũ", "luutru@example.com", "0944 555 667")])[0]["pool_candidate_id"]
    client.post(f"/api/candidates/{archived}/status", headers=HR, json={"action": "archive", "reason": "Hết thời hạn lưu theo chính sách"})
    _select(client, first_job, keep, only_now)

    # A position approved later: it only opens. Nothing of the pool is matched until HR selects.
    jd = (DATA / "jd_samples" / "JD_001.docx").read_bytes()
    job2 = client.post("/api/jobs", headers=HR, files={"file": ("JD_001b.docx", jd)}).json()["id"]
    client.post(f"/api/jobs/{job2}/analyze", headers=HR)
    client.post(f"/api/jobs/{job2}/submit-approval", headers=HR)
    routes = sum(c["schema"] == "RouteDecision" for c in llm.calls)
    llm.responses["RouteDecision"] = [_route(job2)]
    assert client.post(f"/api/jobs/{job2}/approve", headers=HM).json()["status"] == "open"
    assert client.get(f"/api/jobs/{job2}/matches", headers=HR).json() == []
    assert sum(c["schema"] == "RouteDecision" for c in llm.calls) == routes
    # One candidate, two positions, one profile; an archived candidate cannot be selected.
    sel = _select(client, job2, keep, archived)
    assert sel["added"] == 1 and sel["skipped"][0]["pool_candidate_id"] == archived
    assert {m["job_id"] for m in client.get(f"/api/candidates/{keep}", headers=HR).json()["matches"]} == {first_job, job2}

    # A new rubric version for the first position: earlier results are kept but marked stale (BR13); nothing
    # re-runs by itself; HR re-evaluates only the candidates they pick.
    old = {m["pool_candidate_id"]: m["evaluation"]["id"] for m in client.get(f"/api/jobs/{first_job}/matches", headers=HR).json()}
    client.post(f"/api/jobs/{first_job}/new-rubric-version", headers=HR)
    client.post(f"/api/jobs/{first_job}/submit-approval", headers=HR)
    llm.responses["RouteDecision"] = [_route(first_job)]
    client.post(f"/api/jobs/{first_job}/approve", headers=HM)
    now = {m["pool_candidate_id"]: m for m in client.get(f"/api/jobs/{first_job}/matches", headers=HR).json()}
    assert now[keep]["status"] == now[only_now]["status"] == "stale" and now[keep]["rubric_version"] == 1
    with factory() as db:
        assert db.get(Candidate, old[keep]).stale and db.get(Candidate, old[only_now]).stale
    client.post(f"/api/jobs/{first_job}/reevaluate", headers=HR, json={"match_ids": [now[keep]["id"]]})
    now = {m["pool_candidate_id"]: m for m in client.get(f"/api/jobs/{first_job}/matches", headers=HR).json()}
    assert now[keep]["status"] == "evaluated" and now[keep]["rubric_version"] == 2
    assert now[keep]["evaluation"]["id"] != old[keep]
    assert now[only_now]["status"] == "stale"  # not picked: left as it was


def test_feedback_never_changes_the_score_and_contacts_are_recorded(env):
    client, llm, factory, tmp = env
    job_id = _open_job(client)
    llm.responses["RouteDecision"] = [_route(job_id)]
    pc = _upload(client, [_cv(tmp, "Hồ Ngọc Lan", "lan.ho@example.com", "0955 666 777")])[0]["pool_candidate_id"]
    _select(client, job_id, pc)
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
    a = _upload(client, [_cv(tmp, "Mai Lọc Một", "loc1@example.com", "0961 000 001")])[0]["pool_candidate_id"]
    b = _upload(client, [_cv(tmp, "Mai Lọc Hai", "loc2@example.com", "0961 000 002")])[0]["pool_candidate_id"]
    page = client.get("/api/candidates?page_size=1", headers=HR).json()
    assert page["total"] >= 2 and len(page["items"]) == 1 and page["page"] == 1
    skill = CV_STRUCT["skills"][0]
    ids = [c["id"] for c in client.get(f"/api/candidates?skill={skill}&page_size=100", headers=HR).json()["items"]]
    assert a in ids and b in ids  # both CVs were processed right after upload
    client.post(f"/api/candidates/{b}/status", headers=HR, json={"action": "archive", "reason": "Hết hạn lưu trữ"})
    ids = [c["id"] for c in client.get(f"/api/candidates?status=active&skill={skill}&page_size=100", headers=HR).json()["items"]]
    assert a in ids and b not in ids
    assert client.get("/api/candidates?q=UV-%04d" % a, headers=HR).json()["items"][0]["id"] == a
    none = client.get("/api/candidates?education=khong-co-truong-nay", headers=HR).json()
    assert none["total"] == 0


def test_hr_corrects_profile_with_history_and_conflicts_are_flagged(env):
    client, llm, factory, tmp = env
    job_id = _open_job(client)
    llm.responses["RouteDecision"] = [_route(job_id)]
    pc = _upload(client, [_cv(tmp, "Trịnh Sửa Hồ", "sua@example.com", "0962 000 003")])[0]["pool_candidate_id"]
    _select(client, job_id, pc)
    d = client.get(f"/api/candidates/{pc}", headers=HR).json()
    old = d["profile_versions"][0]
    new = {"skills": old["structured"]["skills"] + ["Power BI"]}  # only the edited field is sent
    r = client.post(f"/api/candidates/{pc}/profile", headers=HR, json={"structured": new, "note": ""})
    assert r.status_code == 422  # a reason is required
    r = client.post(f"/api/candidates/{pc}/profile", headers=HR, json={"structured": new, "note": "AI bỏ sót Power BI"})
    assert r.status_code == 200, r.text
    d = r.json()
    top = d["profile_versions"][0]
    assert top["version"] == old["version"] + 1 and top["created_by"] == "hr" and top["note"] == "AI bỏ sót Power BI"
    assert "Power BI" in top["structured"]["skills"] and d["profile_versions"][1]["id"] == old["id"]  # history kept
    assert top["structured"]["experience"] == old["structured"]["experience"]  # fields not sent are kept
    assert d["matches"][0]["status"] == "stale"  # results on the old data are kept, marked for re-evaluation
    assert client.post(f"/api/candidates/{pc}/profile", headers=HM, json={"structured": new, "note": "x y z"}).status_code == 403

    from app.services.pool import profile_conflicts
    c = profile_conflicts({"skills": ["SQL", "Excel"], "experience": [{"title": "BA", "organization": "ABC"}]},
                          {"skills": ["sql"], "experience": []})
    assert c == {"skills": ["Excel"], "experience": ["BA · ABC"]}
    assert profile_conflicts({"skills": ["SQL"]}, {"skills": ["SQL", "Excel"]}) is None


def test_hr_edits_contact_details_and_deletes_a_candidate(env):
    client, llm, factory, tmp = env
    job_id = _open_job(client)
    llm.responses["RouteDecision"] = [_route(job_id)]
    pc = _upload(client, [_cv(tmp, "Lê Văn Xóa", "xoa.le@example.com", "0933 111 222")])[0]["pool_candidate_id"]
    _select(client, job_id, pc)
    detail = client.get(f"/api/candidates/{pc}", headers=HR).json()
    ev_id = detail["matches"][0]["evaluation"]["id"]
    client.post(f"/api/candidates/{pc}/contacts", headers=HR, json={"status": "contacted", "job_id": job_id})

    # Edit: only the fields sent change; bad email refused; Hiring Manager cannot edit.
    r = client.patch(f"/api/candidates/{pc}", headers=HR, json={"phone": "0999 000 111"})
    assert r.status_code == 200 and r.json()["phone"] == "0999 000 111" and r.json()["email"] == "xoa.le@example.com"
    assert client.patch(f"/api/candidates/{pc}", headers=HR, json={"email": "khong-hop-le"}).status_code == 400
    assert client.patch(f"/api/candidates/{pc}", headers=HM, json={"full_name": "X"}).status_code == 403

    # Delete: HR only; removes the person, CV files, evaluations and contacts.
    with factory() as db:
        from app.db.models import CandidateDocumentRecord, CandidateDocumentVersion
        paths = [v.file_path for v in db.execute(
            select(CandidateDocumentVersion).join(CandidateDocumentRecord)
            .where(CandidateDocumentRecord.pool_candidate_id == pc)).scalars()]
    assert paths and all(__import__("os").path.exists(p) for p in paths)
    assert client.delete(f"/api/candidates/{pc}", headers=HM).status_code == 403
    out = client.delete(f"/api/candidates/{pc}", headers=HR)
    assert out.status_code == 200 and out.json()["evaluations"] >= 1
    assert client.get(f"/api/candidates/{pc}", headers=HR).status_code == 404
    assert not any(__import__("os").path.exists(p) for p in paths)
    with factory() as db:
        assert db.get(Candidate, ev_id) is None
        left = db.execute(text("SELECT count(*) FROM candidate_contacts WHERE pool_candidate_id = :p"), {"p": pc}).scalar()
        assert left == 0
    assert all(m["pool_candidate_id"] != pc for m in client.get(f"/api/jobs/{job_id}/matches", headers=HR).json())
    assert client.delete(f"/api/candidates/{pc}", headers=HR).status_code == 404


def test_declared_special_requirements_filter_cvs_and_are_never_read_otherwise(env):
    client, llm, factory, tmp = env
    job_id = _open_job(client)
    llm.responses["RouteDecision"] = [_route(job_id), _route(job_id)]
    tall = _cv(tmp, "Lê Thị Cao", "cao.le@example.com", "0912 111 222", extra="Chiều cao: 1m68")
    short = _cv(tmp, "Phạm Thị Thấp", "thap.pham@example.com", "0912 333 444", extra="Chiều cao: 1m52")
    pcs = [o["pool_candidate_id"] for o in _upload(client, [tall, short])]
    _select(client, job_id, *pcs)
    # No declaration yet: nothing is read or checked, both are evaluated.
    ms = [client.get(f"/api/candidates/{pc}", headers=HR).json()["matches"][0] for pc in pcs]
    assert [m["status"] for m in ms] == ["evaluated", "evaluated"] and all(m["special_check"] is None for m in ms)
    from app.db.models import CandidateDocumentVersion
    with factory() as db:
        assert all(v.protected_attributes is None for v in db.execute(select(CandidateDocumentVersion)).scalars()
                   if v.id in [m["cv_version_id"] for m in ms])

    # HR declares a height requirement: applied at once, by Python, apart from the score.
    job = client.put(f"/api/jobs/{job_id}/special-requirements", headers=HR,
                     json={"items": [{"attribute": "height", "min_value": 160}]}).json()
    assert job["special_filter"] == {"filtered": 1, "restored": 0}
    ms = [client.get(f"/api/candidates/{pc}", headers=HR).json()["matches"][0] for pc in pcs]
    assert ms[0]["special_check"]["result"] == "pass" and ms[0]["status"] == "evaluated"
    assert ms[1]["special_check"]["result"] == "fail" and ms[1]["status"] == "not_matched"
    assert "Chiều cao: từ 160 cm" in ms[1]["reason"]
    assert ms[1]["evaluation"]["total_score"] is not None  # the earlier evaluation is kept, the score untouched
    # The LLM never saw the heights.
    sent = " ".join(d.content for c in llm.calls for d in c["documents"])
    assert "1m68" not in sent and "1m52" not in sent

    # HR removes the requirement: the filtered candidate goes back to HR's queue.
    job = client.put(f"/api/jobs/{job_id}/special-requirements", headers=HR, json={"items": []}).json()
    assert job["special_filter"] == {"filtered": 0, "restored": 1}
    m = client.get(f"/api/candidates/{pcs[1]}", headers=HR).json()["matches"][0]
    assert m["status"] == "needs_hr_review" and m["special_check"] is None


# ---------------------------------------------------------------- review feedback 05/12/2026
def test_reevaluation_on_a_changed_rubric_or_cv_matches_again_first(env):
    """Fit, reason, quotes, CV version and rubric of a result always belong together."""
    from app.db.models import CandidateJobMatch

    client, llm, factory, tmp = env
    job_id = _open_job(client)
    llm.responses["RouteDecision"] = [_route(job_id)]
    pc = _upload(client, [_cv(tmp, "Đinh Lại Đánh", "danh.dinh@example.com", "0961 222 333")])[0]["pool_candidate_id"]
    _select(client, job_id, pc)
    m = client.get(f"/api/candidates/{pc}", headers=HR).json()["matches"][0]
    first_eval = m["evaluation"]["id"]
    with factory() as db:  # the match was made on another rubric than the locked one
        row = db.get(CandidateJobMatch, m["id"])
        row.rubric_id, row.reason, row.status = None, "Lý do của lần matching cũ", "stale"
        db.commit()
    new_route = _route(job_id)
    new_route["matches"][0]["reason"] = "Lý do của lần matching mới"
    llm.responses["RouteDecision"] = [new_route]
    routes_before = sum(c["schema"] == "RouteDecision" for c in llm.calls)
    assert client.post(f"/api/matches/{m['id']}/evaluate", headers=HR).status_code == 200
    m = client.get(f"/api/candidates/{pc}", headers=HR).json()["matches"][0]
    assert sum(c["schema"] == "RouteDecision" for c in llm.calls) == routes_before + 1  # matched again
    assert m["reason"] == "Lý do của lần matching mới" and m["rubric_version"] == 1
    assert m["status"] == "evaluated" and m["evaluation"]["id"] != first_eval
    with factory() as db:
        ev = db.get(Candidate, m["evaluation"]["id"])
        assert ev.cv_version_id == m["cv_version_id"]


def test_evaluation_never_switches_the_rubric_of_a_match_silently(env):
    from app.db.models import CandidateJobMatch
    from app.services import matching

    client, llm, factory, tmp = env
    job_id = _open_job(client)
    llm.responses["RouteDecision"] = [_route(job_id)]
    pc = _upload(client, [_cv(tmp, "Tạ Giữ Bản", "giu.ta@example.com", "0961 444 555")])[0]["pool_candidate_id"]
    _select(client, job_id, pc)
    mid = client.get(f"/api/candidates/{pc}", headers=HR).json()["matches"][0]["id"]
    with factory() as db:
        db.get(CandidateJobMatch, mid).rubric_id = None
        db.commit()
        out = matching.evaluate_matches(db, [mid], orchestrator.ctx())
        m = db.get(CandidateJobMatch, mid)
        assert out == {"evaluated": []} and m.status == "stale" and m.rubric_id is None and "Rubric" in m.error


def test_nothing_scans_the_pool_and_old_rediscovery_endpoints_are_gone(env):
    client, llm, factory, tmp = env
    pcs = [_upload(client, [_cv(tmp, f"Ứng Viên Kho {i}", f"kho{i}@example.com", f"0970 000 00{i}")])[0]["pool_candidate_id"]
           for i in range(2)]
    job_id = _open_job(client)
    assert client.get(f"/api/jobs/{job_id}/matches", headers=HR).json() == []
    assert client.post(f"/api/jobs/{job_id}/rediscover", headers=HR, json={"limit": 5}).status_code in (404, 405, 422)
    assert client.post(f"/api/jobs/{job_id}/candidates", headers=HM, json={"pool_candidate_ids": pcs}).status_code == 403
    # Matching again only runs on the positions the candidate was selected for.
    r = client.post(f"/api/candidates/{pcs[0]}/matching", headers=HR)
    assert r.status_code == 409 and r.json()["error"]["code"] == "not_selected"


def test_removal_keeps_the_pool_and_a_queued_event_never_restores_it(env, monkeypatch):
    from app.db.models import CandidateJobMatch

    client, llm, factory, tmp = env
    job_id = _open_job(client)
    llm.responses["RouteDecision"] = [_route(job_id, fit="partial")]
    pc = _upload(client, [_cv(tmp, "Bỏ Khỏi Vị Trí", "bo.vitri@example.com", "0961 888 999")])[0]["pool_candidate_id"]
    _select(client, job_id, pc)
    m = client.get(f"/api/jobs/{job_id}/matches", headers=HR).json()[0]
    assert m["status"] == "needs_hr_review"

    # HR asks for an evaluation; the event waits in the queue...
    queued = []
    monkeypatch.setattr(orchestrator, "schedule", lambda eid: queued.append(eid))
    assert client.post(f"/api/matches/{m['id']}/evaluate", headers=HR).status_code == 200
    # ...HR removes the candidate meanwhile...
    r = client.delete(f"/api/jobs/{job_id}/candidates/{pc}", headers=HR)
    assert r.status_code == 200 and r.json()["status"] == "removed"
    monkeypatch.undo()
    # ...then the event runs: nothing is evaluated and the match stays removed.
    llm.responses["RouteDecision"] = [_route(job_id)]
    for eid in queued:
        orchestrator.dispatch(eid)
    with factory() as db:
        row = db.get(CandidateJobMatch, m["id"])
        assert row.status == "removed" and row.evaluation_id is None
    assert client.get(f"/api/jobs/{job_id}/matches", headers=HR).json() == []  # not shown as taking part
    # The candidate is still in the pool; special requirements never touch a removed match.
    assert client.get(f"/api/candidates/{pc}", headers=HR).json()["status"] == "active"
    client.put(f"/api/jobs/{job_id}/special-requirements", headers=HR, json={"items": [{"attribute": "height", "min_value": 200}]})
    with factory() as db:
        assert db.get(CandidateJobMatch, m["id"]).status == "removed"
    client.put(f"/api/jobs/{job_id}/special-requirements", headers=HR, json={"items": []})
    # Added back by HR: queued and matched again.
    assert _select(client, job_id, pc)["added"] == 1
    assert client.get(f"/api/jobs/{job_id}/matches", headers=HR).json()[0]["status"] != "removed"


def _cv_without_name_label(tmp_path) -> tuple[str, bytes]:
    d = docx.Document()
    d.add_paragraph("Hoàng Ẩn Danh")  # no "Họ và tên:" label: the PII separation is uncertain
    d.add_paragraph("an.danh@example.com | 0961 123 789")
    for line in BODY:
        d.add_paragraph(line)
    path = tmp_path / "khong_nhan.docx"
    d.save(path)
    return path.name, path.read_bytes()


def test_uncertain_pii_redaction_waits_for_hr_and_never_reaches_the_llm(env):
    client, llm, factory, tmp = env
    calls = len(llm.calls)
    out = _upload(client, [_cv_without_name_label(tmp)])
    pc, vid = out[0]["pool_candidate_id"], out[0]["cv_version_id"]
    d = client.get(f"/api/candidates/{pc}", headers=HR).json()
    v = d["cv_versions"][0]
    assert "pii_redaction_uncertain" in v["parse_warnings"] and v["status"] == "needs_review"
    assert len(llm.calls) == calls  # no structuring, no embedding, nothing sent to the LLM
    red = client.get(f"/api/candidates/{pc}/cv-versions/{vid}/redacted", headers=HR).json()
    assert red["pending"] is True
    assert client.get(f"/api/candidates/{pc}/cv-versions/{vid}/redacted", headers=HM).status_code == 403
    # HR checks the redacted text, hides one more word, and confirms.
    r = client.post(f"/api/candidates/{pc}/cv-versions/{vid}/pii-review", headers=HR, json={"extra_terms": ["Đại học Kinh tế"]})
    assert r.status_code == 200 and r.json()["hidden"] >= 1
    d = client.get(f"/api/candidates/{pc}", headers=HR).json()
    assert d["cv_versions"][0]["status"] == "completed" and "pii_reviewed_by_hr" in d["cv_versions"][0]["parse_warnings"]
    sent = " ".join(doc.content for c in llm.calls[calls:] for doc in c["documents"])
    assert sent and "Đại học Kinh tế" not in sent and "an.danh@example.com" not in sent
    assert client.post(f"/api/candidates/{pc}/cv-versions/{vid}/pii-review", headers=HR, json={}).status_code == 409


def test_batch_screening_never_sends_an_uncertain_redaction_to_the_llm():
    from app.agents.nodes.cv_parsing import process_cv

    class Boom:
        def generate(self, *a, **k):
            raise AssertionError("LLM must not be called")

    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as t:
        name, data = _cv_without_name_label(Path(t))
    out = process_cv(Boom(), name, data)
    assert any(w.value == "pii_redaction_uncertain" for w in out.warnings) and out.structured is None


def test_a_new_cv_never_uses_the_embedding_of_an_older_version():
    from types import SimpleNamespace

    from app.services.matching import version_embedding

    pc = SimpleNamespace(embedding=[0.1, 0.2], profile={"source_version_id": 2, "embedding_version_id": 1})
    assert version_embedding(pc, SimpleNamespace(id=2)) is None  # made from v1: not used for v2
    pc.profile["embedding_version_id"] = 2
    assert version_embedding(pc, SimpleNamespace(id=2)) == [0.1, 0.2]
    pc = SimpleNamespace(embedding=None, profile={"source_version_id": 3, "embedding_version_id": None})
    assert version_embedding(pc, SimpleNamespace(id=3)) is None


def test_hiring_manager_sees_only_what_the_job_needs(env):
    client, llm, factory, tmp = env
    job_id = _open_job(client)
    llm.responses["RouteDecision"] = [_route(job_id)]
    pc = _upload(client, [_cv(tmp, "Quyền Hạn Chế", "quyen@example.com", "0961 555 444")])[0]["pool_candidate_id"]
    _select(client, job_id, pc)
    m = client.get(f"/api/jobs/{job_id}/matches", headers=HR).json()[0]
    ev = m["evaluation"]["id"]
    client.post(f"/api/candidates/{pc}/contacts", headers=HR, json={"status": "contacted", "job_id": job_id, "summary": "Ghi chú nội bộ"})
    client.post(f"/api/evaluations/{ev}/feedback", headers=HR,
                json={"agree": False, "reason_category": "wrong_evidence", "reason": "Ghi chú riêng của HR"})
    assert client.get(f"/api/candidates/{pc}", headers=HM).status_code == 403
    assert client.get("/api/contacts", headers=HM).status_code == 403
    hm = client.get(f"/api/jobs/{job_id}/matches", headers=HM).json()[0]
    assert hm["candidate_code"] and hm["candidate_name"] is None and hm["contact"] is None and hm["special_check"] is None
    assert hm["evaluation"]["total_score"] is not None  # the evaluation itself is for the job
    link = client.get(f"/api/evaluations/{ev}/link", headers=HM).json()
    assert link["contacts"] == [] and link["match"]["candidate_name"] is None
    fb = client.get(f"/api/evaluations/{ev}/feedback", headers=HM).json()
    assert fb[0]["agree"] is False and fb[0]["reason"] is None
    assert client.get(f"/api/evaluations/{ev}/feedback", headers=HR).json()[0]["reason"] == "Ghi chú riêng của HR"


def test_cv_file_survives_losing_the_disk_copy(env):
    from pathlib import Path

    from app.db.models import CandidateDocumentVersion
    from app.services import pool

    client, llm, factory, tmp = env
    name, data = _cv(tmp, "Mất Đĩa", "matdia@example.com", "0961 666 777")
    vid = _upload(client, [(name, data)])[0]["cv_version_id"]
    with factory() as db:
        ver = db.get(CandidateDocumentVersion, vid)
        Path(ver.file_path).unlink()  # the host restarted without a persistent disk
        assert pool.cv_file(db, ver).read_bytes() == data


def test_events_interrupted_by_a_restart_are_recovered(env):
    from datetime import datetime, timedelta, timezone

    client, llm, factory, tmp = env
    old = datetime.now(timezone.utc) - timedelta(hours=1)
    with factory() as db:
        evs = [WorkflowEvent(type="matching_requested", entity_type="pool_candidate", entity_id="999998", payload={},
                             idempotency_key=f"test:stuck:{k}", status=s, attempts=a, result={}, started_at=old)
               for k, (s, a) in enumerate([("running", 1), ("pending", 0), ("running", 3)])]
        db.add_all(evs)
        db.commit()
        ids = [e.id for e in evs]
    out = orchestrator.recover()
    assert out["requeued"] >= 2 and out["failed"] >= 1
    with factory() as db:
        st = [db.get(WorkflowEvent, i) for i in ids]
        assert [e.status for e in st] == ["done", "done", "failed"]
        assert "gián đoạn" in st[2].error
