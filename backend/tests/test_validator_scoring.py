"""F16 Evidence Validator (L1 + L2 rules) and F18/F19 deterministic scoring."""

import pytest

from app import tools
from app.schemas.common import Priority, QuoteMatchType, RequirementStatus as S
from app.schemas.cv import CVSegment
from app.services.scoring import ScoringCriterion, calculate_score
from app.services.validator import check_quote_existence, rule_based_support

SEGS = [
    CVSegment(segment_id="p1-b5", page=1, paragraph=5,
              text="• Phỏng vấn trưởng phòng nhân sự 3 buổi, tổng hợp yêu cầu thành 18 User Story và 6 Use\nCase."),
    CVSegment(segment_id="p1-b6", page=1, paragraph=6, text="• Viết truy vấn SQL (JOIN, GROUP BY) trên SQL Server."),
    CVSegment(segment_id="p2-b1", page=2, paragraph=1, text="Mong muốn được học SQL nâng cao trong tương lai."),
]


def test_l1_exact_with_offsets():
    c = check_quote_existence("Viết truy vấn SQL (JOIN, GROUP BY)", SEGS)
    assert c.exists and c.match_type is QuoteMatchType.exact and c.segment_id == "p1-b6" and c.page == 1
    assert SEGS[1].text[c.char_start:c.char_end] == "Viết truy vấn SQL (JOIN, GROUP BY)"


def test_l1_normalized_handles_linebreak_case_and_dash():
    c = check_quote_existence("tổng hợp yêu cầu thành 18 user story và 6 use case", SEGS)
    assert c.exists and c.match_type is QuoteMatchType.normalized and c.segment_id == "p1-b5"


def test_l1_fuzzy_locates_and_replaces_with_verbatim_span():
    c = check_quote_existence("Viết truy vấn SQL (JOIN, GROUP BY) trên SQL Sever.", SEGS)  # typo
    assert c.exists and c.match_type is QuoteMatchType.fuzzy_located
    assert c.quote in SEGS[1].text  # stored evidence is verbatim CV text


def test_l1_rejects_fabricated_quote():
    for q in ("Thành thạo Power BI và Tableau", "Viết 50 User Story", ""):
        assert not check_quote_existence(q, SEGS).exists


def test_l2_rules_reject_aspiration():
    assert rule_based_support("Mong muốn được học SQL nâng cao")[0] is False
    assert rule_based_support("I want to learn SQL")[0] is False
    assert rule_based_support("Viết truy vấn SQL (JOIN, GROUP BY)")[0] is None


def test_validate_evidence_tool_and_input_validation():
    out = tools.call("validate_evidence", quote="Mong muốn được học SQL nâng cao", segments=SEGS)
    assert out["check"].exists and out["rule_support"] is False
    with pytest.raises(tools.ToolError) as e:
        tools.call("validate_evidence", quote=123, segments="nope")
    assert e.value.code == "invalid_input"
    with pytest.raises(tools.ToolError):
        tools.call("delete_database")


CRIT = [
    ScoringCriterion("C01", Priority.must_have, 30, "A"),
    ScoringCriterion("C02", Priority.must_have, 30, "A"),
    ScoringCriterion("C03", Priority.should_have, 30, "B"),
    ScoringCriterion("C04", Priority.nice_to_have, 10, "B"),
]


def test_score_formula_groups_and_flags():
    sc = calculate_score("CAND-001", 1, CRIT, ["A", "B"],
                         {"C01": S.supported, "C02": S.insufficient_information, "C03": S.partial, "C04": S.missing})
    assert sc.total_score == 45.0  # 30 + 0 + 15 + 0
    assert sc.group_scores == {"A": 50.0, "B": 37.5}
    assert sc.must_have_flags == ["C02"]


def test_missing_and_insufficient_both_zero_but_flagged():
    a = calculate_score("CAND-001", 1, CRIT, ["A", "B"], {c.criterion_id: S.missing for c in CRIT})
    b = calculate_score("CAND-001", 1, CRIT, ["A", "B"], {c.criterion_id: S.insufficient_information for c in CRIT})
    assert a.total_score == b.total_score == 0 and a.must_have_flags == b.must_have_flags == ["C01", "C02"]


def test_scoring_is_deterministic_and_bounded():
    statuses = {"C01": S.partial, "C02": S.supported, "C03": S.partial, "C04": S.supported}
    results = {calculate_score("CAND-001", 1, CRIT, ["A", "B"], statuses).model_dump_json() for _ in range(200)}
    assert len(results) == 1
    full = calculate_score("CAND-001", 1, CRIT, ["A", "B"], {c.criterion_id: S.supported for c in CRIT})
    assert full.total_score == 100.0 and not full.must_have_flags


def test_scoring_requires_status_for_every_criterion():
    with pytest.raises(ValueError):
        calculate_score("CAND-001", 1, CRIT, ["A", "B"], {"C01": S.supported})
