"""Agent 3 contracts (Tracker F14–F17; PROJECT_CONTEXT §7.3)."""

from pydantic import BaseModel, Field, model_validator

from app.core.config import get_settings
from app.schemas.common import (
    CANDIDATE_ID_PATTERN,
    CRITERION_ID_PATTERN,
    QuoteMatchType,
    RequirementStatus,
)

_settings = get_settings()


class LLMQuote(BaseModel):
    """A quote as proposed by the LLM, before validation."""

    quote: str = Field(min_length=1, max_length=_settings.max_quote_chars)
    segment_id: str | None = None


class LLMCriterionJudgement(BaseModel):
    """Raw LLM output per criterion. Untrusted until it passes the Evidence Validator."""

    criterion_id: str = Field(pattern=CRITERION_ID_PATTERN)
    status: RequirementStatus
    quotes: list[LLMQuote] = Field(default=[], max_length=_settings.max_quotes_per_criterion)
    rationale: str = ""


class Evidence(BaseModel):
    quote: str = Field(min_length=1, max_length=_settings.max_quote_chars)
    segment_id: str | None = None
    page: int | None = None
    paragraph: int | None = None
    char_start: int | None = None
    char_end: int | None = None
    quote_exists: bool
    match_type: QuoteMatchType
    support_correct: bool | None = Field(default=None, description="None = not evaluated (L1 failed)")
    support_reason: str | None = None
    retry_count: int = Field(default=0, ge=0)


class CriterionAssessment(BaseModel):
    candidate_id: str = Field(pattern=CANDIDATE_ID_PATTERN)
    criterion_id: str = Field(pattern=CRITERION_ID_PATTERN)
    status: RequirementStatus
    evidence: list[Evidence] = Field(default=[], max_length=_settings.max_quotes_per_criterion)
    rationale: str = ""
    attempts: int = Field(default=1, ge=1, le=_settings.evidence_max_retry + 1)
    downgraded: bool = False
    downgrade_reason: str | None = None

    @model_validator(mode="after")
    def _supported_needs_valid_evidence(self) -> "CriterionAssessment":
        # PROJECT_CONTEXT §7.3: supported/partial only when evidence passes BOTH layers.
        if self.status in (RequirementStatus.supported, RequirementStatus.partial):
            if not any(e.quote_exists and e.support_correct for e in self.evidence):
                raise ValueError("supported/partial requires at least one evidence passing both validator layers")
        return self
