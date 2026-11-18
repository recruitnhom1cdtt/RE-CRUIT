"""Rubric contract (Tracker F08, F09; PROJECT_CONTEXT §7.9)."""

from datetime import datetime

from pydantic import BaseModel, Field, model_validator

from app.schemas.common import CRITERION_ID_PATTERN, EvidenceType, Priority, RubricStatus

MIN_GROUPS = 4
MAX_GROUPS = 7


class LevelDescriptors(BaseModel):
    supported: str = Field(min_length=1, description="What fully meeting the criterion looks like")
    partial: str = Field(min_length=1, description="What partially meeting the criterion looks like")


class RubricCriterion(BaseModel):
    criterion_id: str = Field(pattern=CRITERION_ID_PATTERN)
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    priority: Priority
    weight_raw: float = Field(gt=0)
    weight_normalized: float | None = Field(default=None, ge=0, le=100)
    competency_group: str = Field(min_length=1)
    level_descriptors: LevelDescriptors
    accepted_evidence_types: list[EvidenceType] = []
    # Traceability: the JD requirement this criterion comes from, and whether that text was found
    # verbatim in the JD (checked by Python, not the LLM). None for criteria added by HR without a source.
    jd_source: str | None = None
    jd_source_verified: bool | None = None


class RubricDraft(BaseModel):
    """What Agent 1 proposes. Weights are normalised by Python, never by the LLM."""

    competency_groups: list[str] = Field(description="Ordered radar axes; order is fixed by the rubric")
    criteria: list[RubricCriterion] = Field(min_length=1)
    rationale: str | None = None

    @model_validator(mode="after")
    def _check_consistency(self) -> "RubricDraft":
        groups = self.competency_groups
        if len(set(groups)) != len(groups):
            raise ValueError("competency_groups must be unique")
        if not (MIN_GROUPS <= len(groups) <= MAX_GROUPS):
            raise ValueError(f"competency_groups must have {MIN_GROUPS}-{MAX_GROUPS} entries")
        ids = [c.criterion_id for c in self.criteria]
        if len(set(ids)) != len(ids):
            raise ValueError("criterion_id must be unique")
        unknown = {c.competency_group for c in self.criteria} - set(groups)
        if unknown:
            raise ValueError(f"criteria reference unknown competency groups: {sorted(unknown)}")
        empty = set(groups) - {c.competency_group for c in self.criteria}
        if empty:
            raise ValueError(f"competency groups without criteria: {sorted(empty)}")
        return self


class RubricOut(RubricDraft):
    id: int
    job_id: int
    version: int
    status: RubricStatus
    parent_rubric_id: int | None = None
    hr_reviewed_by_role: str | None = None
    hr_reviewed_at: datetime | None = None
    approved_by_role: str | None = None
    approved_at: datetime | None = None
    created_at: datetime
