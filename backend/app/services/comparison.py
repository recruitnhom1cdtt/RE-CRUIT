"""Agent 4 deterministic parts (Tracker F23, F24): candidate comparison, reference shortlist,
radar data. Tools `build_comparison` and `generate_radar_data`.

No score threshold and no automatic rejection: the shortlist is a ranked reference with an
explanation built from data by template (never free LLM text). Hiring Manager decides.
"""

from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal

from app.schemas.common import Priority, RequirementStatus as S, STATUS_CONTRIBUTION
from app.schemas.scoring import ComparisonCell, ComparisonRow, RadarData, RadarSeries

MAX_RADAR_CANDIDATES = 3
GAP_STATUSES = (S.partial, S.missing, S.insufficient_information)


@dataclass(frozen=True)
class CriterionInfo:
    criterion_id: str
    name: str
    priority: Priority
    weight_normalized: float
    competency_group: str


@dataclass(frozen=True)
class CandidateResultInfo:
    candidate_id: str
    total_score: float
    group_scores: dict[str, float]
    must_have_flags: list[str]
    statuses: dict[str, S]


def _explanation(c: CandidateResultInfo, criteria: list[CriterionInfo]) -> str:
    by_id = {k.criterion_id: k for k in criteria}
    n = len(criteria)
    sup = sum(1 for s in c.statuses.values() if s is S.supported)
    par = sum(1 for s in c.statuses.values() if s is S.partial)
    # Round half-up like the UI does (Python's :.1f rounds 11.25 to 11.2 while the browser shows 11.3).
    shown = Decimal(str(c.total_score)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP)
    parts = [f"Điểm {shown}/100; đáp ứng {sup}/{n} tiêu chí, đáp ứng một phần {par}."]
    if c.must_have_flags:
        parts.append("Must-have chưa có đủ bằng chứng: " + ", ".join(f"{f} {by_id[f].name}" for f in c.must_have_flags) + ".")
    gaps = sorted(
        (k for k in criteria if c.statuses[k.criterion_id] in GAP_STATUSES and k.criterion_id not in c.must_have_flags),
        key=lambda k: -k.weight_normalized,
    )[:3]
    if gaps:
        parts.append("Khoảng trống chính: " + ", ".join(k.name for k in gaps) + ".")
    return " ".join(parts)


def build_comparison(candidates: list[CandidateResultInfo], criteria: list[CriterionInfo]) -> list[ComparisonRow]:
    ranked = sorted(candidates, key=lambda c: (-c.total_score, len(c.must_have_flags), c.candidate_id))
    rows = []
    for rank, c in enumerate(ranked, start=1):
        rows.append(ComparisonRow(
            candidate_id=c.candidate_id,
            rank=rank,
            total_score=c.total_score,
            must_have_flags=c.must_have_flags,
            gaps=[k.criterion_id for k in criteria if c.statuses[k.criterion_id] in GAP_STATUSES],
            explanation=_explanation(c, criteria),
            cells=[
                ComparisonCell(
                    criterion_id=k.criterion_id, status=c.statuses[k.criterion_id], weight_normalized=k.weight_normalized,
                    contribution=round(float(STATUS_CONTRIBUTION[c.statuses[k.criterion_id]]) * k.weight_normalized, 2),
                )
                for k in criteria
            ],
        ))
    return rows


def generate_radar_data(candidates: list[CandidateResultInfo], competency_groups: list[str]) -> RadarData:
    if len(candidates) > MAX_RADAR_CANDIDATES:
        raise ValueError(f"at most {MAX_RADAR_CANDIDATES} candidates per radar chart")
    return RadarData(
        axes=list(competency_groups),  # fixed order from the rubric
        series=[RadarSeries(candidate_id=c.candidate_id, values=[c.group_scores.get(g, 0.0) for g in competency_groups])
                for c in candidates],
    )
