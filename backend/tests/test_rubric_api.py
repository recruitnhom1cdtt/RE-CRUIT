"""F09 end-to-end through the API with a fake LLM: upload JD -> Agent 1 -> HITL lifecycle."""

import pytest

from app.services.llm import set_llm
from tests.conftest import DATA
from tests.fakes import JD_ANALYSIS, RUBRIC_PROPOSAL, FakeLLM

HR = {"X-Role": "hr"}
HM = {"X-Role": "hiring_manager"}


@pytest.fixture
def fake_llm():
    llm = FakeLLM({"JDAnalysis": [JD_ANALYSIS], "LLMRubricProposal": [RUBRIC_PROPOSAL]})
    set_llm(llm)
    yield llm
    set_llm(None)


def _upload_and_analyze(client) -> dict:
    jd = (DATA / "jd_samples" / "JD_001.docx").read_bytes()
    r = client.post("/api/jobs", headers=HR, files={"file": ("JD_001.docx", jd)})
    assert r.status_code == 200, r.text
    job_id = r.json()["id"]
    r = client.post(f"/api/jobs/{job_id}/analyze", headers=HR)
    assert r.status_code == 200, r.text
    return r.json()["rubric"]


def _edit_payload(rubric: dict, **change) -> dict:
    crits = [
        {k: c[k] for k in ("name", "description", "priority", "weight_raw", "competency_group",
                           "level_descriptors", "accepted_evidence_types")}
        for c in rubric["criteria"]
    ]
    crits[0].update(change)
    return {"competency_groups": rubric["competency_groups"], "criteria": crits}


def test_hiring_manager_cannot_upload_or_analyze(api_client, fake_llm):
    jd = (DATA / "jd_samples" / "JD_001.docx").read_bytes()
    assert api_client.post("/api/jobs", headers=HM, files={"file": ("JD_001.docx", jd)}).status_code == 403


def test_upload_rejects_non_pdf_docx(api_client):
    r = api_client.post("/api/jobs", headers=HR, files={"file": ("jd.txt", b"hello")})
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_file"


def test_full_rubric_lifecycle(api_client, fake_llm):
    rubric = _upload_and_analyze(api_client)
    rid = rubric["id"]
    assert rubric["status"] == "draft" and rubric["version"] == 1
    assert round(sum(c["weight_normalized"] for c in rubric["criteria"]), 2) == 100.0
    assert rubric["excluded_requirements"]

    # HR edits weights -> renormalised
    r = api_client.put(f"/api/rubrics/{rid}", headers=HR, json=_edit_payload(rubric, weight_raw=40))
    assert r.status_code == 200, r.text
    assert round(sum(c["weight_normalized"] for c in r.json()["criteria"]), 2) == 100.0

    # HM cannot approve before HR review; HR cannot approve at all
    assert api_client.post(f"/api/rubrics/{rid}/approve", headers=HM).status_code == 409
    assert api_client.post(f"/api/rubrics/{rid}/hr-review", headers=HR).json()["status"] == "hr_reviewed"
    assert api_client.post(f"/api/rubrics/{rid}/approve", headers=HR).status_code == 403

    # Editing after review sends it back to draft
    r = api_client.put(f"/api/rubrics/{rid}", headers=HR, json=_edit_payload(rubric, name="Đổi tên"))
    assert r.json()["status"] == "draft"
    api_client.post(f"/api/rubrics/{rid}/hr-review", headers=HR)

    r = api_client.post(f"/api/rubrics/{rid}/approve", headers=HM)
    assert r.status_code == 200 and r.json()["status"] == "approved_locked"
    assert r.json()["approved_by_role"] == "hiring_manager" and r.json()["hr_reviewed_by_role"] == "hr"

    # Locked -> immutable; new version starts as draft
    r = api_client.put(f"/api/rubrics/{rid}", headers=HR, json=_edit_payload(rubric, weight_raw=5))
    assert r.status_code == 409 and r.json()["error"]["code"] == "rubric_locked"
    r = api_client.post(f"/api/rubrics/{rid}/new-version", headers=HR)
    assert r.json()["status"] == "draft" and r.json()["version"] == 2 and r.json()["parent_rubric_id"] == rid


def test_invalid_edit_rejected(api_client, fake_llm):
    rubric = _upload_and_analyze(api_client)
    payload = _edit_payload(rubric, competency_group="Nhóm không tồn tại")
    r = api_client.put(f"/api/rubrics/{rubric['id']}", headers=HR, json=payload)
    assert r.status_code == 422 and r.json()["error"]["code"] == "rubric_invalid"
