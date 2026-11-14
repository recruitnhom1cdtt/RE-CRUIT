"""Agent 2 contracts (Tracker F10–F13). Everything here except `CandidateIdentity` is
PII-free and may enter the evaluation payload."""

from pydantic import BaseModel, Field

from app.schemas.common import CANDIDATE_ID_PATTERN, ParseStatus, ParseWarning


class CVSegment(BaseModel):
    """A source-located chunk of the REDACTED CV text. Evidence quotes point to these."""

    segment_id: str
    page: int | None = Field(default=None, ge=1)
    paragraph: int | None = Field(default=None, ge=0)
    text: str


class ParseResult(BaseModel):
    status: ParseStatus
    warnings: list[ParseWarning] = []
    page_count: int | None = None
    segments: list[CVSegment] = []
    error_message: str | None = None


class EducationItem(BaseModel):
    # School name/ranking is intentionally NOT captured: it must never be used as a proxy
    # for ability (PROJECT_CONTEXT §7.7).
    degree_or_major: str | None = None
    period: str | None = None
    details: list[str] = []


class ExperienceItem(BaseModel):
    title: str
    kind: str = Field(description="work | internship | course_project | personal_project | competition | extracurricular")
    period: str | None = None
    bullets: list[str] = []
    segment_ids: list[str] = []


class CVStructured(BaseModel):
    education: list[EducationItem] = []
    experience: list[ExperienceItem] = []
    skills: list[str] = []
    certifications: list[str] = []
    languages: list[str] = []


class CandidateIdentity(BaseModel):
    """HR-only PII mapping (PROJECT_CONTEXT §7.6). Never sent to the LLM, logs or traces."""

    candidate_id: str = Field(pattern=CANDIDATE_ID_PATTERN)
    original_filename: str | None = None
    full_name: str | None = None
    email: str | None = None
    phone: str | None = None
    address: str | None = None
    date_of_birth: str | None = None
    gender: str | None = None
    hometown: str | None = None
    marital_status: str | None = None
    national_id: str | None = None
    social_links: list[str] = []
    photo_present: bool = False
