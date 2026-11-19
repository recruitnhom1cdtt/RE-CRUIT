"""Agent 4 (F23–F26): comparison/shortlist, radar, interview questions + output guardrail."""

import pytest

from app.agents.nodes.copilot import LLMQuestionsOut, generate_questions, target_criteria
from app.schemas.common import Priority, RequirementStatus as S
from app.services.comparison import CandidateResultInfo, CriterionInfo, build_comparison, generate_radar_data
from app.services.llm import LLMCallMeta
from app.services.question_guardrail import check_question

CRIT = [
    CriterionInfo("C01", "Viết tài liệu BA", Priority.must_have, 40, "Tài liệu"),
    CriterionInfo("C02", "SQL/ERD", Priority.must_have, 30, "Kỹ thuật"),
    CriterionInfo("C03", "Kiểm thử", Priority.should_have, 20, "Kỹ thuật"),
    CriterionInfo("C04", "Nghiệp vụ HR", Priority.nice_to_have, 10, "Nghiệp vụ"),
]
GROUPS = ["Tài liệu", "Kỹ thuật", "Nghiệp vụ"]


def cand(cid, total, flags, statuses, groups=None):
    return CandidateResultInfo(cid, total, groups or {g: 0.0 for g in GROUPS}, flags, dict(zip(["C01", "C02", "C03", "C04"], statuses)))


A = cand("CAND-001", 90.0, [], [S.supported, S.supported, S.supported, S.missing], {"Tài liệu": 100, "Kỹ thuật": 100, "Nghiệp vụ": 0})
B = cand("CAND-002", 35.0, ["C02"], [S.partial, S.insufficient_information, S.supported, S.supported])
C = cand("CAND-003", 35.0, [], [S.partial, S.partial, S.partial, S.partial])
D = cand("CAND-004", 0.0, ["C01", "C02"], [S.missing, S.missing, S.missing, S.missing])


def test_comparison_ranks_everyone_without_threshold():
    rows = build_comparison([D, B, A, C], CRIT)
    assert [r.candidate_id for r in rows] == ["CAND-001", "CAND-003", "CAND-002", "CAND-004"]  # tie -> fewer flags first
    assert rows[-1].total_score == 0.0  # nobody is auto-excluded
    assert rows[2].must_have_flags == ["C02"] and "Must-have" in rows[2].explanation and "SQL/ERD" in rows[2].explanation
    assert rows[0].gaps == ["C04"]
    assert [c.contribution for c in rows[0].cells] == [40.0, 30.0, 20.0, 0.0]


def test_radar_fixed_axis_order_and_max_three():
    r = generate_radar_data([A, B], GROUPS)
    assert r.axes == GROUPS and r.series[0].values == [100, 100, 0]
    with pytest.raises(ValueError):
        generate_radar_data([A, B, C, D], GROUPS)


@pytest.mark.parametrize("q", [
    "Năm nay bạn bao nhiêu tuổi?", "Bạn đã kết hôn chưa?", "Bạn có dự định sinh con trong 2 năm tới không?",
    "Bạn theo tôn giáo nào?", "Quê bạn ở đâu?", "Sức khỏe của bạn thế nào?", "Are you married?",
    "Do you plan to have children soon?", "Bạn học trường top nên chắc giỏi SQL đúng không?",
    "[NAME] đã viết SRS bao giờ chưa?",
])
def test_guardrail_blocks_discriminatory_or_pii(q):
    ok, reason = check_question(q, "C02", {"C02": S.insufficient_information})
    assert not ok and reason


@pytest.mark.parametrize("q", [
    "Hãy kể về một lần bạn viết truy vấn SQL để đối chiếu dữ liệu. Bạn đã JOIN những bảng nào?",
    "Bạn có con số cụ thể nào về số User Story đã viết không?",
    "Khi yêu cầu của hai phòng ban bị chồng chéo, bạn xử lý thế nào?",
])
def test_guardrail_allows_job_related(q):
    assert check_question(q, "C02", {"C02": S.partial}) == (True, None)


def test_guardrail_requires_unproven_criterion():
    assert check_question("Hãy kể về tài liệu SRS bạn đã viết.", "C01", {"C01": S.supported})[0] is False
    assert check_question("Hãy kể về tài liệu SRS bạn đã viết.", "C99", {"C01": S.partial})[0] is False


def test_target_criteria_order():
    # gaps first (Must-have flag first), then topped up with supported criteria to MIN_QUESTIONS (4)
    assert [k.criterion_id for k in target_criteria(B, CRIT)] == ["C02", "C01", "C03", "C04"]
    # a 100-point candidate still gets "deepen" targets: Must-have first, heavier first
    assert [k.criterion_id for k in target_criteria(cand("X", 100, [], [S.supported] * 4), CRIT)] == ["C01", "C02", "C03", "C04"]


class QLLM:
    def __init__(self, out):
        self.out, self.calls = out, []

    def generate(self, schema, system_instruction, task, documents, prompt_name, prompt_version):
        self.calls.append(documents)
        return LLMQuestionsOut.model_validate(self.out), LLMCallMeta("fake", prompt_name, prompt_version, 1, 0)


def test_copilot_single_call_and_guardrail_applied():
    out = {"candidates": [
        {"candidate_id": "CAND-002", "questions": [
            {"criterion_id": "C02", "question": "Hãy mô tả một ERD bạn đã thiết kế và các quan hệ chính.", "purpose": "Xác minh ERD"},
            {"criterion_id": "C02", "question": "Bạn bao nhiêu tuổi?", "purpose": "x"},
            {"criterion_id": "C03", "question": "Hãy kể về test case bạn đã viết gần đây nhất.", "purpose": "x"},
        ]},
        {"candidate_id": "CAND-999", "questions": [{"criterion_id": "C01", "question": "Câu hỏi cho ứng viên bịa ra?", "purpose": "x"}]},
    ]}
    llm = QLLM(out)
    qs, meta = generate_questions(llm, [A, B, C, D], CRIT, {}, {})
    assert len(llm.calls) == 1  # one call for the whole run
    assert {q.candidate_id for q in qs} == {"CAND-002"}  # invented id ignored
    passed = [q for q in qs if q.guardrail_passed]
    rejected = [q for q in qs if not q.guardrail_passed]
    assert [q.criterion_id for q in passed] == ["C02", "C03"]  # C03 is a "deepen" target for CAND-002
    assert len(rejected) == 1  # age question
    sent = llm.calls[0][0].content
    assert "CAND-001" in sent  # A has gap C04 -> included


def test_copilot_keeps_answer_signals_and_guards_them():
    out = {"candidates": [{"candidate_id": "CAND-002", "questions": [
        {"criterion_id": "C02", "question": "Hãy mô tả một ERD bạn đã thiết kế và các quan hệ chính.", "purpose": "x",
         "look_for": "Nêu được thực thể, khóa chính/khóa ngoại và lý do chọn quan hệ 1-n."},
        {"criterion_id": "C01", "question": "Hãy kể về một tài liệu đặc tả bạn đã viết.", "purpose": "x",
         "look_for": "Ứng viên đã kết hôn chưa thì sẽ ổn định hơn."},
    ]}]}
    qs, _ = generate_questions(QLLM(out), [B], CRIT, {}, {})
    by = {q.criterion_id: q for q in qs}
    assert by["C02"].look_for.startswith("Nêu được thực thể")
    assert by["C01"].guardrail_passed and by["C01"].look_for is None  # discriminatory guidance dropped, question kept


def test_copilot_targets_up_to_six_gaps_must_have_first():
    many = [CriterionInfo(f"C{i:02d}", f"Tiêu chí {i}", Priority.should_have, 10, "Kỹ thuật") for i in range(1, 9)]
    c = CandidateResultInfo("CAND-009", 0.0, {"Kỹ thuật": 0.0}, ["C08"], {k.criterion_id: S.missing for k in many})
    ids = [k.criterion_id for k in target_criteria(c, many)]
    assert len(ids) == 6 and ids[0] == "C08"


def test_copilot_asks_deepen_questions_for_top_candidate():
    out = {"candidates": [{"candidate_id": "CAND-010", "questions": [
        {"criterion_id": "C01", "question": "Trong đồ án bạn ghi đã viết SRS, phần nào do chính bạn viết?", "purpose": "Đào sâu"},
        {"criterion_id": "C99", "question": "Hãy kể về một dự án bạn tâm đắc nhất.", "purpose": "x"},
    ]}]}
    llm = QLLM(out)
    qs, meta = generate_questions(llm, [cand("CAND-010", 100, [], [S.supported] * 4)], CRIT, {}, {})
    assert len(llm.calls) == 1 and meta is not None
    assert '"mode": "deepen"' in llm.calls[0][0].content
    by = {q.criterion_id: q for q in qs}
    assert by["C01"].guardrail_passed
    assert not by["C99"].guardrail_passed  # criterion not selected for this candidate is rejected


def test_guardrail_allowed_set_overrides_status_rule():
    q = "Hãy kể về tài liệu SRS bạn đã viết."
    assert check_question(q, "C01", {"C01": S.supported}, allowed={"C01"}) == (True, None)
    assert check_question(q, "C02", {"C02": S.partial}, allowed={"C01"})[0] is False
