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
    assert not any("Nam giới" in t for t in by_text)  # the agent added it on its own: removed
    kinds = {n["type"] for n in notes}
    assert {"lowered_ai_must_have", "added_missing_must_have", "removed_ai_protected"} <= kinds
    jd = jd_agent.render_jd(_req(), final)
    assert "nam" not in jd.lower().replace("năm", "") and "tuổi" not in jd.lower()
    assert "Yêu cầu bắt buộc" in jd and "Số lượng cần tuyển: 2" in jd


def test_hr_own_special_requirement_stays_in_the_jd():
    req = _req(must_have="Viết User Story\nNữ, dưới 25 tuổi")
    chk = jd_agent.check_draft(req, LLMJDDraft(**GOOD))
    assert chk["missing"] == ["Nữ, dưới 25 tuổi"]  # HR wrote it: never removed automatically
    final, notes = jd_agent.finalize(req, LLMJDDraft(**_draft([("Viết User Story", "must_have"), ("Nữ, dưới 25 tuổi", "must_have"),
                                                               ("SQL", "should_have"), ("Excel", "should_have")])))
    assert "Nữ, dưới 25 tuổi" in [r.text for r in final.requirements]
    assert not any(n["type"] == "removed_ai_protected" for n in notes)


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


def test_requisition_needs_only_core_info_and_a_short_description(env):
    client, _ = env
    empty = {**REQ, "must_have": "", "responsibilities": "", "summary": None, "brief": None}
    r = client.post("/api/requisitions", headers=HR, json=empty)
    assert r.status_code == 422 and "mô tả ngắn" in r.json()["error"]["message"]
    # Title + a short description is enough: must-haves, level and the rest are optional.
    req = jd_agent.Requisition(title="Kế toán tổng hợp", brief="Cần 1 kế toán tổng hợp cho chi nhánh, biết MISA.")
    assert req.level is None and req.must_have == ""
    # With no HR must-have, the agent's own must-haves are lowered (never invented as mandatory), no retry round.
    final, notes = jd_agent.finalize(req, LLMJDDraft(**GOOD))
    assert all(r.priority != "must_have" for r in final.requirements)
    assert jd_agent.check_draft(req, LLMJDDraft(**GOOD))["problems"] == [] or all(
        "Không được tự thêm" not in p for p in jd_agent.check_draft(req, LLMJDDraft(**GOOD))["problems"])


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


def test_declared_special_requirements_are_listed_in_the_jd():
    srs = [{"attribute": "gender", "value": "female"}, {"attribute": "height", "min_value": 160}]
    out = jd_agent.special_requirements_for(_req(special_requirements=srs))
    assert [s["text"] for s in out] == ["Giới tính: Nữ", "Chiều cao: từ 160 cm"]
    jd = jd_agent.render_jd(_req(special_requirements=srs), jd_agent.finalize(_req(), LLMJDDraft(**GOOD))[0])
    section4 = jd[jd.index(jd_agent.SECTIONS[3]):jd.index(jd_agent.SECTIONS[4])]
    assert "Yêu cầu đặc thù – Giới tính: Nữ" in section4 and "Chiều cao: từ 160 cm" in section4


def test_special_requirement_shape_is_checked():
    from pydantic import ValidationError

    from app.services.protected import SpecialRequirement

    for bad in ({"attribute": "gender", "value": "x"}, {"attribute": "age"}, {"attribute": "age", "min_value": 30, "max_value": 20},
                {"attribute": "hometown", "value": ""}):
        with pytest.raises(ValidationError):
            SpecialRequirement(**bad)


def test_attributes_are_read_from_the_cv_by_python_and_checked():
    from datetime import date

    from app.services.protected import check, extract_attributes, normalize, SpecialRequirement

    cv = ["Họ và tên: Trần Thị Mẫu | Giới tính: Nữ", "Ngày sinh: 15/03/2003", "Chiều cao: 1m65",
          "Quê quán: Hải Phòng", "Tình trạng hôn nhân: Độc thân", "Kỹ năng: SQL"]
    found = extract_attributes(cv, today=date(2026, 12, 4))
    found.pop("_v")
    assert found == {"gender": "female", "age": 23, "height": 165.0, "hometown": "Hải Phòng", "marital_status": "single"}
    reqs = normalize([SpecialRequirement(attribute="gender", value="female"),
                      SpecialRequirement(attribute="age", min_value=18, max_value=25),
                      SpecialRequirement(attribute="height", min_value=160),
                      SpecialRequirement(attribute="hometown", value="Hà Nội, Hải Phòng")])
    assert check(reqs, found)["result"] == "pass"
    assert check(reqs, {**found, "height": 155.0})["result"] == "fail"
    assert check(reqs, {"gender": "female"})["result"] == "unknown"  # not written in the CV: HR checks, never guessed
    assert {k: v for k, v in extract_attributes(["Kỹ năng: SQL, Excel", "Kinh nghiệm: 2 năm"]).items() if k != "_v"} == {}


def test_special_requirements_never_guess_and_never_drop_on_gender_marital_or_hometown():
    from datetime import date

    from app.services.protected import check, extract_attributes, normalize_place

    today = date(2026, 12, 5)
    # Invalid or incomplete dates of birth: unknown, never a made-up birthday.
    assert "age" not in extract_attributes(["Ngày sinh: 31/02/2000"], today)
    assert "age" not in extract_attributes(["Ngày sinh: 15/03"], today)
    # Only the year: the age is a range, shown as not exact.
    found = extract_attributes(["Năm sinh: 2000"], today)
    assert found.get("age") is None and found["age_range"] == [25, 26]
    age = [{"attribute": "age", "min_value": 26, "max_value": 30}]
    item = check(age, found)["items"][0]
    assert item["result"] == "unknown" and "chưa chính xác" in item["value_found"]
    assert check([{"attribute": "age", "min_value": 20, "max_value": 30}], found)["result"] == "pass"
    assert check([{"attribute": "age", "min_value": 30}], found)["result"] == "fail"
    # Place names are normalized; no substring matching ("Nam Định" is not "Hà Nam").
    assert normalize_place("TP.HCM") == normalize_place("Thành phố Hồ Chí Minh") == normalize_place("Sài Gòn")
    assert check([{"attribute": "hometown", "value": "TP HCM"}], {"hometown": "Quận 1, Sài Gòn"})["result"] == "pass"
    assert check([{"attribute": "hometown", "value": "Nam Định"}], {"hometown": "Huyện Duy Tiên, Hà Nam"})["result"] == "review"
    # Gender / marital status / hometown never remove a candidate automatically: HR reviews.
    assert check([{"attribute": "gender", "value": "female"}], {"gender": "male"})["result"] == "review"
    assert check([{"attribute": "marital_status", "value": "single"}], {"marital_status": "married"})["result"] == "review"
    # Appearance cannot be read from a CV text.
    assert check([{"attribute": "appearance", "value": "ưa nhìn"}], {})["result"] == "unknown"


def test_protected_criteria_never_reach_the_rubric():
    from app.agents.nodes.job_analysis import LLMRubricProposal, build_draft

    prop = LLMRubricProposal(**RUBRIC_PROPOSAL)
    bad = prop.criteria[0].model_copy(update={"name": "Độ tuổi phù hợp", "jd_requirement": "Dưới 25 tuổi"})
    draft = build_draft(prop.model_copy(update={"criteria": prop.criteria + [bad]}), "intern")
    assert all("tuổi" not in c.name.lower() for c in draft.draft.criteria)
    assert any("Dưới 25 tuổi" in e.requirement for e in draft.excluded_requirements)


def test_special_requirements_are_declared_directly_and_kept_out_of_the_rubric(env):
    client, _ = env
    out = client.post("/api/requisitions", headers=HR, json=REQ).json()
    jid, rid = out["job_id"], out["rubric_id"]
    sr = {"attribute": "height", "min_value": 160}
    assert client.put(f"/api/jobs/{jid}/special-requirements", headers=HM, json={"items": [sr]}).status_code == 403
    r = client.put(f"/api/jobs/{jid}/special-requirements", headers=HR, json={"items": [{"attribute": "height"}]})
    assert r.status_code == 422
    job = client.put(f"/api/jobs/{jid}/special-requirements", headers=HR, json={"items": [sr]}).json()
    assert job["special_requirements"][0]["text"] == "Chiều cao: từ 160 cm"  # in force at once, no approval
    assert "status" not in job["special_requirements"][0]
    # The rubric scores professional competencies only.
    rub = client.get(f"/api/rubrics/{rid}", headers=HR).json()
    crit = [{k: c[k] for k in ("name", "description", "priority", "competency_group", "weight_raw",
                               "accepted_evidence_types", "level_descriptors") if k in c} for c in rub["criteria"]]
    crit[0]["name"] = "Ngoại hình ưa nhìn"
    r = client.put(f"/api/rubrics/{rid}", headers=HR, json={"competency_groups": rub["competency_groups"], "criteria": crit})
    assert r.status_code == 422 and r.json()["error"]["code"] == "protected_attribute_criterion"


def test_pii_removes_appearance_fields():
    from app.schemas.cv import CVSegment
    from app.services.pii import redact_segments

    segs = [CVSegment(segment_id=f"s{i}", text=t) for i, t in enumerate(["Chiều cao: 1m70", "Cân nặng: 60kg", "Kỹ năng: SQL"])]
    out = " ".join(s.text for s in redact_segments(segs).segments)
    assert "1m70" not in out and "60kg" not in out and "SQL" in out
