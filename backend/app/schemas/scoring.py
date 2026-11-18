"""Scoring and Agent 4 contracts (Tracker F18, F19, F23–F26)."""

from pydantic import BaseModel, Field

from app.schemas.common import CANDIDATE_ID_PATTERN, CRITERION_ID_PATTERN, RequirementStatus


class CandidateScore(BaseModel):
    candidate_id: str = Field(pattern=CANDIDATE_ID_PATTERN)
    rubric_id: int
    total_score: float = Field(ge=0, le=100)
    group_scores: dict[str, float]
    must_have_flags: list[str] = Field(description="criterion_ids of must-have criteria lacking accepted evidence")
    scoring_version: str = "v1"


class ComparisonCell(BaseModel):
    criterion_id: str
    status: RequirementStatus
    weight_normalized: float
    contribution: float


class ComparisonRow(BaseModel):
    candidate_id: str
    rank: int
    total_score: float
    must_have_flags: list[str]
    gaps: list[str] = Field(description="criterion_ids that are partial / missing / insufficient_information")
    explanation: str = Field(description="Built from data by template, not free LLM text")
    cells: list[ComparisonCell]


class RadarSeries(BaseModel):
    candidate_id: str
    values: list[float] = Field(description="Same order as axes, 0-100")


class RadarData(BaseModel):
    axes: list[str] = Field(description="Fixed order from rubric.competency_groups")
    series: list[RadarSeries] = Field(max_length=3)


class InterviewQuestion(BaseModel):
    candidate_id: str = Field(pattern=CANDIDATE_ID_PATTERN)
    criterion_id: str = Field(pattern=CRITERION_ID_PATTERN)
    question: str = Field(min_length=5)
    purpose: str
    look_for: str | None = None  # signals of a good answer, shown to the interviewer
    question_bank_ref: str | None = None
    guardrail_passed: bool = False
    guardrail_reason: str | None = None
