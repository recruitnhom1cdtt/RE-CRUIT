import pytest
from pydantic import ValidationError

from app.schemas.common import QuoteMatchType, RequirementStatus
from app.schemas.evidence import CriterionAssessment, Evidence, LLMCriterionJudgement
from app.schemas.rubric import RubricDraft


def _criterion(cid: str, group: str, priority: str = "must_have", weight: float = 10) -> dict:
    return {
        "criterion_id": cid,
        "name": f"Criterion {cid}",
        "description": "desc",
        "priority": priority,
        "weight_raw": weight,
        "competency_group": group,
        "level_descriptors": {"supported": "full", "partial": "some"},
    }


GROUPS = ["G1", "G2", "G3", "G4"]


def _draft(**overrides) -> dict:
    data = {"competency_groups": GROUPS, "criteria": [_criterion(f"C0{i+1}", g) for i, g in enumerate(GROUPS)]}
    data.update(overrides)
    return data


def test_requirement_status_has_exactly_four_values():
    assert {s.value for s in RequirementStatus} == {"supported", "partial", "missing", "insufficient_information"}


def test_valid_rubric_draft():
    assert len(RubricDraft(**_draft()).criteria) == 4


@pytest.mark.parametrize("groups", [["G1", "G2", "G3"], [f"G{i}" for i in range(8)]])
def test_rubric_rejects_group_count_outside_4_to_7(groups):
    crits = [_criterion(f"C{i+10}", g) for i, g in enumerate(groups)]
    with pytest.raises(ValidationError):
        RubricDraft(competency_groups=groups, criteria=crits)


def test_rubric_rejects_unknown_group_and_duplicate_ids():
    bad_group = _draft(criteria=[_criterion("C01", "G1"), _criterion("C02", "G2"), _criterion("C03", "G3"), _criterion("C04", "X")])
    with pytest.raises(ValidationError):
        RubricDraft(**bad_group)
    dup = _draft(criteria=[_criterion("C01", g) for g in GROUPS])
    with pytest.raises(ValidationError):
        RubricDraft(**dup)


def test_rubric_rejects_non_positive_weight():
    with pytest.raises(ValidationError):
        RubricDraft(**_draft(criteria=[_criterion("C01", "G1", weight=0)] + [_criterion(f"C0{i+2}", g) for i, g in enumerate(GROUPS[1:])]))


def test_llm_judgement_rejects_invalid_status_and_too_many_quotes():
    with pytest.raises(ValidationError):
        LLMCriterionJudgement(criterion_id="C01", status="meets")
    with pytest.raises(ValidationError):
        LLMCriterionJudgement(criterion_id="C01", status="supported", quotes=[{"quote": "x"}] * 4)


def test_quote_longer_than_300_chars_rejected():
    with pytest.raises(ValidationError):
        LLMCriterionJudgement(criterion_id="C01", status="supported", quotes=[{"quote": "a" * 301}])


def _ev(exists: bool, support: bool | None) -> Evidence:
    return Evidence(
        quote="Viết 18 User Story",
        quote_exists=exists,
        match_type=QuoteMatchType.exact if exists else QuoteMatchType.not_found,
        support_correct=support,
    )


def test_supported_requires_evidence_passing_both_layers():
    with pytest.raises(ValidationError):
        CriterionAssessment(candidate_id="CAND-001", criterion_id="C01", status="supported", evidence=[_ev(True, False)])
    with pytest.raises(ValidationError):
        CriterionAssessment(candidate_id="CAND-001", criterion_id="C01", status="partial", evidence=[])
    ok = CriterionAssessment(candidate_id="CAND-001", criterion_id="C01", status="supported", evidence=[_ev(True, True)])
    assert ok.status is RequirementStatus.supported


def test_missing_needs_no_evidence_and_attempts_capped_at_three():
    CriterionAssessment(candidate_id="CAND-001", criterion_id="C01", status="missing")
    with pytest.raises(ValidationError):
        CriterionAssessment(candidate_id="CAND-001", criterion_id="C01", status="missing", attempts=4)


def test_candidate_id_format():
    with pytest.raises(ValidationError):
        CriterionAssessment(candidate_id="Nguyen Van A", criterion_id="C01", status="missing")
