"""JD agent: hiring request -> JD -> rubric draft, stopping at the human review gate.
The HM's must-haves are always kept, the agent cannot add must-haves of its own, discriminatory
requirements never reach the JD, and the JD cannot change once its rubric is locked."""

import pytest

from app.services import jd_agent
from app.services.jd_agent import LLMJDDraft, Requisition
from app.services.llm import set_llm
from tests.fakes import JD_ANALYSIS, RUBRIC_PROPOSAL, FakeLLM

HR = {"X-Role": "hr"}
HM = {"X-Role": "hiring_manager"}

REQ = {"title": "Thực tập sinh Business Analyst", "department": "Khối Công nghệ", "level": "intern", "headcount": 2,
       "responsibilities": "Hỗ trợ BA thu thập yêu cầu\nVẽ quy trình",
       "must_have": "Viết User Story\nVẽ BPMN\nSQL cơ bản", "nice_to_have": "Biết Figma",
       "notes": "Ưu tiên nam, dưới 25 tuổi"}


def _req(**kw):
    return Requisition(**{**REQ, **kw})


def _draft(reqs, duties=3):
    return {"title": "Thực tập sinh Business Analyst", "summary": "Tham gia dự án chuyển đổi số.",
            "responsibilities": [f"Nhiệm vụ {i}" for i in range(duties)],
            "requirements": [{"text": t, "priority": p, "from_request": True} for t, p in reqs],
            "open_questions": ["Cần thành thạo SQL đến mức nào?"]}


GOOD = _draft([("Có kinh nghiệm viết User Story (đồ án hoặc thực tập)", "must_have"), ("Vẽ được quy trình BPMN", "must_have"),
               ("SQL cơ bản: SELECT, JOIN", "must_have"), ("Biết Figma", "nice_to_have"), ("Kỹ năng giao tiếp", "should_have")])


def test_finalize_keeps_requested_must_haves_and_lowers_ai_must_haves():
    draft = LLMJDDraft(**_draft([("Viết User Story", "must_have"), ("Thành thạo Power BI", "must_have"),
                                  ("Nam giới, ngoại hình ưa nhìn", "should_have"), ("Giao tiếp tốt", "should_have")]))
    final, notes = jd_agent.finalize(_req(), draft)
    by_text = {r.text: r.priority for r in final.requirements}
    assert by_text["Viết User Story"] == "must_have"
    assert by_text["Thành thạo Power BI"] == "should_have"  # the agent may not invent a must-have
    assert by_text["Vẽ BPMN"] == "must_have" and by_text["SQL cơ bản"] == "must_have"  # missed ones added back
    assert not any("Nam giới" in t for t in by_text)
    kinds = {n["type"] for n in notes}
    assert {"lowered_ai_must_have", "added_missing_must_have", "removed_discriminatory", "request_discriminatory"} <= kinds
    jd = jd_agent.render_jd(_req(), final)
    assert "nam" not in jd.lower().replace("năm", "") and "tuổi" not in jd.lower()
    assert "Yêu cầu bắt buộc" in jd and "Số lượng cần tuyển: 2" in jd


def test_discriminatory_must_have_in_request_is_not_required():
    chk = jd_agent.check_draft(_req(must_have="Viết User Story\nNữ, dưới 25 tuổi"), LLMJDDraft(**GOOD))
    assert chk["must_items"] == ["Viết User Story"] and not chk["missing"]


def test_agent_corrects_its_draft_once_when_checks_fail():
    bad = _draft([("Viết User Story", "must_have"), ("Giao tiếp", "should_have"), ("Excel", "should_have"),
                  ("Figma", "nice_to_have")])
    llm = FakeLLM({"LLMJDDraft": [bad, GOOD]})
    final, meta = jd_agent.draft_jd(_Db(), llm, _req())
    assert meta["rounds"] == 2 and meta["problems_per_round"][1] == []
    assert "Thiếu yêu cầu bắt buộc" in llm.calls[1]["task"]  # the problems were fed back to the model


class _Db:
    """Minimal stand-in: no similar JDs in the organisation."""

    def execute(self, *_):
        class R:
            def scalars(self):
                return []
        return R()


# ---------------------------------------------------------------- API
@pytest.fixture
def env(api_client):
    from app.services import orchestrator

    llm = FakeLLM({"LLMJDDraft": [GOOD], "JDAnalysis": [JD_ANALYSIS], "LLMRubricProposal": [RUBRIC_PROPOSAL]})
    set_llm(llm)
    orchestrator.overrides["llm"] = llm
    yield api_client, llm
    set_llm(None)


def test_requisition_creates_jd_and_rubric_draft_then_waits_for_humans(env):
    client, llm = env
    assert client.post("/api/requisitions", headers=HM, json=REQ).status_code == 403  # HR files the request
    r = client.post("/api/requisitions", headers=HR, json=REQ)
    assert r.status_code == 200, r.text
    out = r.json()
    assert out["rubric_id"] and out["analysis_error"] is None
    job = client.get(f"/api/jobs/{out['job_id']}", headers=HR).json()
    assert job["origin"] == "jd_agent" and job["requisition"]["headcount"] == 2
    assert job["status"] == "draft" and job["jd_version"] == 1 and job["conversation"][0]["role"] == "agent"
    assert "Viết User Story" in job["raw_text"] or "User Story" in job["raw_text"]
    assert any(n["type"] == "request_discriminatory" for n in job["jd_draft"]["notes"])
    rubric = client.get(f"/api/rubrics/{out['rubric_id']}", headers=HR).json()
    assert rubric["status"] == "draft"  # the agent never approves

    tasks = client.get("/api/agent/tasks", headers=HR).json()
    assert any(t["kind"] == "submit" and t["href"] == f"/jobs/{out['job_id']}" for t in tasks)
    actions = client.get(f"/api/agent/actions?job_id={out['job_id']}", headers=HR).json()
    assert {"jd_drafted", "rubric_drafted"} <= {a["action"] for a in actions}

    client.post(f"/api/jobs/{out['job_id']}/submit-approval", headers=HR)
    assert client.get(f"/api/jobs/{out['job_id']}", headers=HR).json()["status"] == "pending_approval"
    tasks = client.get("/api/agent/tasks", headers=HM).json()
    assert any(t["kind"] == "approve" and t["href"] == f"/jobs/{out['job_id']}" for t in tasks)


def test_jd_versions_and_rubric_follow_the_latest_jd(env):
    client, _ = env
    out = client.post("/api/requisitions", headers=HR, json=REQ).json()
    jid = out["job_id"]
    text = client.get(f"/api/jobs/{jid}", headers=HR).json()["raw_text"] + "\nQuyền lợi\n- Phụ cấp 3 triệu/tháng"
    job = client.put(f"/api/jobs/{jid}/text", headers=HR, json={"raw_text": text}).json()
    assert job["jd_version"] == 2 and job["rubric_outdated"] is True  # a new JD version, never an overwrite
    assert [v["version"] for v in job["jd_versions"]] == [2, 1]
    r = client.post(f"/api/jobs/{jid}/submit-approval", headers=HR)
    assert r.status_code == 409 and r.json()["error"]["code"] == "rubric_outdated"
    rid = client.post(f"/api/jobs/{jid}/analyze", headers=HR).json()["rubric"]["id"]
    assert client.post(f"/api/jobs/{jid}/submit-approval", headers=HR).status_code == 200
    r = client.post(f"/api/jobs/{jid}/approve", headers=HM)
    assert r.status_code == 200 and r.json()["status"] == "open" and r.json()["opened_at"]
    assert client.get(f"/api/rubrics/{rid}", headers=HR).json()["status"] == "approved_locked"
    # After approval a JD change opens a new rubric version that must be approved again; the locked one stays.
    job = client.put(f"/api/jobs/{jid}/text", headers=HR, json={"raw_text": text + "\nThêm"}).json()
    assert job["status"] == "open" and job["latest_rubric"]["status"] == "draft" and job["locked_rubric"]["id"] == rid


def test_requisition_needs_must_haves(env):
    client, _ = env
    r = client.post("/api/requisitions", headers=HR, json={**REQ, "must_have": ""})
    assert r.status_code == 422


# ---------------------------------------------------------------- 7-section JD + protected attributes
def test_jd_has_the_seven_sections_and_no_invented_salary():
    final, _ = jd_agent.finalize(_req(salary_benefits="Phụ cấp 3 triệu/tháng", application_deadline="31/12/2026"),
                                 LLMJDDraft(**GOOD))
    jd = jd_agent.render_jd(_req(salary_benefits="Phụ cấp 3 triệu/tháng", application_deadline="31/12/2026"), final)
    positions_ = [jd.index(h) for h in jd_agent.SECTIONS]
    assert positions_ == sorted(positions_)  # all 7 headings, in order
    assert "Phụ cấp 3 triệu/tháng" in jd and "31/12/2026" in jd
    bare = jd_agent.render_jd(_req(), final)
    assert "HR bổ sung" in bare  # salary/deadline are never made up


def test_only_hr_confirmed_special_requirements_are_kept():
    sr = {"attribute": "gender", "requirement": "Nữ", "justification": "Công việc tư vấn tại phòng thay đồ nữ.",
          "hr_confirmed": True}
    out = jd_agent.special_requirements_for(_req(special_requirements=[sr, {**sr, "attribute": "age", "hr_confirmed": False}]))
    assert [s["attribute"] for s in out] == ["gender"] and out[0]["status"] == "pending_approval"
    assert "Nữ" not in jd_agent.render_jd(_req(special_requirements=[sr]), jd_agent.finalize(_req(), LLMJDDraft(**GOOD))[0])


def test_protected_criteria_never_reach_the_rubric():
    from app.agents.nodes.job_analysis import LLMRubricProposal, build_draft

    prop = LLMRubricProposal(**RUBRIC_PROPOSAL)
    bad = prop.criteria[0].model_copy(update={"name": "Độ tuổi phù hợp", "jd_requirement": "Dưới 25 tuổi"})
    draft = build_draft(prop.model_copy(update={"criteria": prop.criteria + [bad]}), "intern")
    assert all("tuổi" not in c.name.lower() for c in draft.draft.criteria)
    assert any("Dưới 25 tuổi" in e.requirement for e in draft.excluded_requirements)


def test_special_requirements_need_confirmation_and_hm_approval(env):
    client, _ = env
    out = client.post("/api/requisitions", headers=HR, json=REQ).json()
    jid, rid = out["job_id"], out["rubric_id"]
    sr = {"attribute": "appearance", "requirement": "Chiều cao từ 1m60", "hr_confirmed": False,
          "justification": "Người mẫu trình diễn đồng phục theo kích cỡ chuẩn của nhà may."}
    r = client.put(f"/api/jobs/{jid}/special-requirements", headers=HR, json={"items": [sr]})
    assert r.status_code == 422
    assert client.put(f"/api/jobs/{jid}/special-requirements", headers=HM,
                      json={"items": [{**sr, "hr_confirmed": True}]}).status_code == 403
    job = client.put(f"/api/jobs/{jid}/special-requirements", headers=HR, json={"items": [{**sr, "hr_confirmed": True}]}).json()
    assert job["special_requirements"][0]["status"] == "pending_approval"
    assert "1m60" not in job["raw_text"]  # never in the JD the AI reads for the rubric
    # A rubric criterion on a protected attribute is refused, even when HR types it in.
    rub = client.get(f"/api/rubrics/{rid}", headers=HR).json()
    crit = [{k: c[k] for k in ("name", "description", "priority", "competency_group", "weight_raw",
                               "accepted_evidence_types", "level_descriptors") if k in c} for c in rub["criteria"]]
    crit[0]["name"] = "Ngoại hình ưa nhìn"
    r = client.put(f"/api/rubrics/{rid}", headers=HR, json={"competency_groups": rub["competency_groups"], "criteria": crit})
    assert r.status_code == 422 and r.json()["error"]["code"] == "protected_attribute_criterion"
    client.post(f"/api/jobs/{jid}/submit-approval", headers=HR)
    job = client.post(f"/api/jobs/{jid}/approve", headers=HM).json()
    assert job["special_requirements"][0]["status"] == "approved"


def test_pii_removes_appearance_fields():
    from app.schemas.cv import CVSegment
    from app.services.pii import redact_segments

    segs = [CVSegment(segment_id=f"s{i}", text=t) for i, t in enumerate(["Chiều cao: 1m70", "Cân nặng: 60kg", "Kỹ năng: SQL"])]
    out = " ".join(s.text for s in redact_segments(segs).segments)
    assert "1m70" not in out and "60kg" not in out and "SQL" in out
