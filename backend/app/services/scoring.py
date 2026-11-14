"""Deterministic Python scoring (Tracker F18, F19; PROJECT_CONTEXT §7.2, §7.4). Tool `calculate_score`.

contribution: supported=1, partial=0.5, missing=insufficient_information=0
total        = Σ contribution_i × w_norm_i                      (0–100)
group[g]     = Σ_{i∈g} contribution_i × w_norm_i / Σ_{i∈g} w_norm_i × 100
must_flag    = must_have criteria with status missing / insufficient_information
LLM output never enters this function except as validated status labels.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.schemas.common import STATUS_CONTRIBUTION, Priority, RequirementStatus
from app.schemas.scoring import CandidateScore

SCORING_VERSION = "v1"
_Q = Decimal("0.01")


@dataclass(frozen=True)
class ScoringCriterion:
    criterion_id: str
    priority: Priority
    weight_normalized: float
    competency_group: str


def _d(x: float | str) -> Decimal:
    return Decimal(str(x))


def calculate_score(
    candidate_id: str,
    rubric_id: int,
    criteria: list[ScoringCriterion],
    competency_groups: list[str],
    statuses: dict[str, RequirementStatus],
) -> CandidateScore:
    missing = [c.criterion_id for c in criteria if c.criterion_id not in statuses]
    if missing:
        raise ValueError(f"no status for criteria: {missing}")

    total = Decimal(0)
    group_num = {g: Decimal(0) for g in competency_groups}
    group_den = {g: Decimal(0) for g in competency_groups}
    flags = []
    for c in criteria:
        status = RequirementStatus(statuses[c.criterion_id])
        contrib = _d(STATUS_CONTRIBUTION[status]) * _d(c.weight_normalized)
        total += contrib
        group_num[c.competency_group] += contrib
        group_den[c.competency_group] += _d(c.weight_normalized)
        if c.priority == Priority.must_have and status in (
            RequirementStatus.missing, RequirementStatus.insufficient_information
        ):
            flags.append(c.criterion_id)

    groups = {
        g: float((group_num[g] / group_den[g] * 100).quantize(_Q, ROUND_HALF_UP)) if group_den[g] else 0.0
        for g in competency_groups
    }
    return CandidateScore(
        candidate_id=candidate_id,
        rubric_id=rubric_id,
        total_score=float(total.quantize(_Q, ROUND_HALF_UP)),
        group_scores=groups,
        must_have_flags=flags,
        scoring_version=SCORING_VERSION,
    )
