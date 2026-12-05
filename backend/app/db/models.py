"""PostgreSQL schema (Tracker F21; IMPLEMENTATION_PLAN §5.2).

Privacy rule (PROJECT_CONTEXT §7.6): PII lives ONLY in `candidate_identities` (per screening) and
`pool_identities` (per person in the Candidate Pool), plus original file names. No other table may
store names, contacts or sensitive attributes. `cv_documents` / document versions hold the CV text as written (not redacted since 05/12/2026).

RE:CRUIT 2.0 vocabulary: `pool_candidates` is the Candidate (one person); `candidates` (CAND-xxx) is one
Screening Evaluation of one CV version against one rubric version.
"""

from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from app.core.config import get_settings
from app.schemas.common import (
    KnowledgeSource,
    ParseStatus,
    Priority,
    QuoteMatchType,
    RequirementStatus,
    RubricStatus,
    RunStatus,
)


def _enum(e: type, name: str) -> Enum:
    return Enum(e, name=name, values_callable=lambda x: [m.value for m in x])


class Base(DeclarativeBase):
    pass


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Job(TimestampMixin, Base):
    __tablename__ = "jobs"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(300))
    source_filename: Mapped[str | None] = mapped_column(String(300))
    # Hidden from the JD list (wrong upload, duplicate). Nothing is deleted: locked rubrics and runs
    # stay intact for audit; HR can unhide.
    archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    # Position info set by HR (the title extracted from the file/AI is only a fallback).
    custom_title: Mapped[str | None] = mapped_column(String(300))
    department: Mapped[str | None] = mapped_column(String(200))
    raw_text: Mapped[str] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(10))
    # "upload" (HR uploaded a JD file) or "jd_agent" (drafted by the JD agent from a hiring request)
    origin: Mapped[str] = mapped_column(String(20), default="upload", server_default="upload")
    # Hiring request (yêu cầu tuyển dụng) the position was opened from: title, level, headcount, needs...
    requisition: Mapped[dict | None] = mapped_column(JSONB)
    # JD agent output kept for review: requirements with their source, checks, open questions for the HM
    jd_draft: Mapped[dict | None] = mapped_column(JSONB)
    # Special requirements on personal attributes (gender, age, height, ...) declared by HR. Used by Python to
    # filter matched CVs; never part of the rubric, never seen by the LLM (services/protected.py).
    special_requirements: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    # Job Position lifecycle: draft -> pending_approval -> open -> paused / closed / cancelled.
    # Only `open` positions take part in matching (BR01).
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft")
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # HR <-> Job Creation Agent conversation: [{role: "agent"|"hr", text, at, jd_version}]
    conversation: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    # Hiring Manager's request for changes (shown to HR until the next submission)
    review_comment: Mapped[str | None] = mapped_column(Text)

    rubrics: Mapped[list["Rubric"]] = relationship(back_populates="job")


class JDAnalysisRecord(TimestampMixin, Base):
    __tablename__ = "jd_analyses"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    analysis: Mapped[dict] = mapped_column(JSONB)
    model: Mapped[str | None] = mapped_column(String(100))
    prompt_version: Mapped[str | None] = mapped_column(String(50))


class Rubric(TimestampMixin, Base):
    __tablename__ = "rubrics"
    __table_args__ = (UniqueConstraint("job_id", "version", name="uq_rubric_job_version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[RubricStatus] = mapped_column(_enum(RubricStatus, "rubric_status"), default=RubricStatus.draft)
    parent_rubric_id: Mapped[int | None] = mapped_column(ForeignKey("rubrics.id"))
    competency_groups: Mapped[list] = mapped_column(JSONB)
    rationale: Mapped[str | None] = mapped_column(Text)
    # JD requirements Agent 1 proposed NOT to score (eligibility/logistics, CXN-15); HR/HM decide.
    excluded_requirements: Mapped[list] = mapped_column(JSONB, default=list, server_default="[]")
    # LangGraph thread paused at the HITL interrupt for this rubric (F28)
    workflow_thread_id: Mapped[str | None] = mapped_column(String(100))
    # JD version the rubric was derived from (BR02: JD and rubric are versioned together)
    jd_version_id: Mapped[int | None] = mapped_column(ForeignKey("job_descriptions.id", ondelete="SET NULL"))
    hr_reviewed_by_role: Mapped[str | None] = mapped_column(String(50))
    hr_reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by_role: Mapped[str | None] = mapped_column(String(50))
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    job: Mapped[Job] = relationship(back_populates="rubrics")
    criteria: Mapped[list["RubricCriterionRecord"]] = relationship(
        back_populates="rubric", order_by="RubricCriterionRecord.order_index", cascade="all, delete-orphan"
    )


class RubricCriterionRecord(Base):
    __tablename__ = "rubric_criteria"
    __table_args__ = (UniqueConstraint("rubric_id", "criterion_id", name="uq_rubric_criterion"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    rubric_id: Mapped[int] = mapped_column(ForeignKey("rubrics.id", ondelete="CASCADE"))
    criterion_id: Mapped[str] = mapped_column(String(10))
    name: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text)
    priority: Mapped[Priority] = mapped_column(_enum(Priority, "priority"))
    weight_raw: Mapped[float] = mapped_column(Float)
    weight_normalized: Mapped[float | None] = mapped_column(Float)
    competency_group: Mapped[str] = mapped_column(String(200))
    level_descriptors: Mapped[dict] = mapped_column(JSONB)
    accepted_evidence_types: Mapped[list] = mapped_column(JSONB, default=list)
    order_index: Mapped[int] = mapped_column(Integer)
    jd_source: Mapped[str | None] = mapped_column(Text)
    jd_source_verified: Mapped[bool | None] = mapped_column(Boolean)

    rubric: Mapped[Rubric] = relationship(back_populates="criteria")


class ScreeningRun(TimestampMixin, Base):
    __tablename__ = "screening_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id"))
    rubric_id: Mapped[int] = mapped_column(ForeignKey("rubrics.id"))
    status: Mapped[RunStatus] = mapped_column(_enum(RunStatus, "run_status"), default=RunStatus.pending)
    thread_id: Mapped[str | None] = mapped_column(String(100))
    model_name: Mapped[str | None] = mapped_column(String(100))
    prompt_versions: Mapped[dict] = mapped_column(JSONB, default=dict)
    langfuse_trace_id: Mapped[str | None] = mapped_column(String(100))
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Candidate(TimestampMixin, Base):
    """PII-free. id format CAND-001 (global sequence `candidate_seq`)."""

    __tablename__ = "candidates"
    __table_args__ = (CheckConstraint("id ~ '^CAND-[0-9]{3,}$'", name="ck_candidate_id_format"),)
    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("screening_runs.id", ondelete="CASCADE"))
    file_sha256: Mapped[str] = mapped_column(String(64))
    file_type: Mapped[str] = mapped_column(String(10))
    page_count: Mapped[int | None] = mapped_column(Integer)
    parse_status: Mapped[ParseStatus] = mapped_column(_enum(ParseStatus, "parse_status"))
    parse_warnings: Mapped[list] = mapped_column(JSONB, default=list)
    parse_error: Mapped[str | None] = mapped_column(Text)
    screening_error: Mapped[str | None] = mapped_column(Text)
    # Traceability (BR12): the person, the CV version and the match this evaluation belongs to.
    pool_candidate_id: Mapped[int | None] = mapped_column(ForeignKey("pool_candidates.id", ondelete="SET NULL"))
    cv_version_id: Mapped[int | None] = mapped_column(ForeignKey("candidate_document_versions.id", ondelete="SET NULL"))
    match_id: Mapped[int | None] = mapped_column(ForeignKey("candidate_job_matches.id", ondelete="SET NULL"))
    # BR13: superseded by a newer CV or rubric version; kept for audit, never overwritten.
    stale: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")


class CandidateIdentity(Base):
    """HR-ONLY PII mapping. Never joined into evaluation payloads, logs or traces."""

    __tablename__ = "candidate_identities"
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), primary_key=True)
    original_filename: Mapped[str | None] = mapped_column(String(300))
    full_name: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(50))
    address: Mapped[str | None] = mapped_column(Text)
    date_of_birth: Mapped[str | None] = mapped_column(String(50))
    gender: Mapped[str | None] = mapped_column(String(20))
    hometown: Mapped[str | None] = mapped_column(String(200))
    marital_status: Mapped[str | None] = mapped_column(String(50))
    national_id: Mapped[str | None] = mapped_column(String(50))
    social_links: Mapped[list] = mapped_column(JSONB, default=list)
    photo_present: Mapped[bool] = mapped_column(Boolean, default=False)


class CVDocument(Base):
    __tablename__ = "cv_documents"
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), primary_key=True)
    segments: Mapped[list] = mapped_column(JSONB)
    structured: Mapped[dict | None] = mapped_column(JSONB)
    injection_suspected: Mapped[bool] = mapped_column(Boolean, default=False)


class CriterionAssessmentRecord(TimestampMixin, Base):
    __tablename__ = "criterion_assessments"
    __table_args__ = (UniqueConstraint("run_id", "candidate_id", "criterion_id", name="uq_assessment"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("screening_runs.id", ondelete="CASCADE"))
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"))
    criterion_id: Mapped[str] = mapped_column(String(10))
    status: Mapped[RequirementStatus] = mapped_column(_enum(RequirementStatus, "requirement_status"))
    attempts: Mapped[int] = mapped_column(Integer, default=1)
    downgraded: Mapped[bool] = mapped_column(Boolean, default=False)
    downgrade_reason: Mapped[str | None] = mapped_column(Text)
    rationale: Mapped[str | None] = mapped_column(Text)

    evidence: Mapped[list["EvidenceRecord"]] = relationship(cascade="all, delete-orphan")


class EvidenceRecord(Base):
    __tablename__ = "evidence"
    id: Mapped[int] = mapped_column(primary_key=True)
    assessment_id: Mapped[int] = mapped_column(ForeignKey("criterion_assessments.id", ondelete="CASCADE"))
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"))
    quote: Mapped[str] = mapped_column(String(get_settings().max_quote_chars))
    segment_id: Mapped[str | None] = mapped_column(String(50))
    page: Mapped[int | None] = mapped_column(Integer)
    paragraph: Mapped[int | None] = mapped_column(Integer)
    char_start: Mapped[int | None] = mapped_column(Integer)
    char_end: Mapped[int | None] = mapped_column(Integer)
    quote_exists: Mapped[bool] = mapped_column(Boolean)
    match_type: Mapped[QuoteMatchType] = mapped_column(_enum(QuoteMatchType, "quote_match_type"))
    support_correct: Mapped[bool | None] = mapped_column(Boolean)
    support_reason: Mapped[str | None] = mapped_column(Text)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)


class CandidateScoreRecord(TimestampMixin, Base):
    __tablename__ = "candidate_scores"
    run_id: Mapped[int] = mapped_column(ForeignKey("screening_runs.id", ondelete="CASCADE"), primary_key=True)
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), primary_key=True)
    total_score: Mapped[float] = mapped_column(Float)
    group_scores: Mapped[dict] = mapped_column(JSONB)
    must_have_flags: Mapped[list] = mapped_column(JSONB, default=list)
    scoring_version: Mapped[str] = mapped_column(String(20))


class InterviewQuestionRecord(TimestampMixin, Base):
    __tablename__ = "interview_questions"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("screening_runs.id", ondelete="CASCADE"))
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"))
    criterion_id: Mapped[str] = mapped_column(String(10))
    question: Mapped[str] = mapped_column(Text)
    purpose: Mapped[str | None] = mapped_column(Text)
    question_bank_ref: Mapped[str | None] = mapped_column(String(100))
    look_for: Mapped[str | None] = mapped_column(Text)
    guardrail_passed: Mapped[bool] = mapped_column(Boolean)
    guardrail_reason: Mapped[str | None] = mapped_column(Text)


class KnowledgeItem(TimestampMixin, Base):
    __tablename__ = "knowledge_items"
    __table_args__ = (UniqueConstraint("source", "key", name="uq_knowledge_source_key"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[KnowledgeSource] = mapped_column(_enum(KnowledgeSource, "knowledge_source"))
    key: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    item_metadata: Mapped[dict] = mapped_column("metadata", JSONB, default=dict)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(get_settings().embedding_dim))


class CandidateDecision(Base):
    """The human decision on a candidate (HR / Hiring Manager). The AI never writes this table and
    nothing is decided automatically; scores only inform the decision."""

    __tablename__ = "candidate_decisions"
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"), primary_key=True)
    status: Mapped[str] = mapped_column(String(30))
    note: Mapped[str | None] = mapped_column(Text)
    decided_by_role: Mapped[str] = mapped_column(String(50))
    decided_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Feedback(TimestampMixin, Base):
    """Tester feedback collected in the hosted trial. Free text only; testers are told not to enter
    personal data, and the API rejects messages that look like they contain an email or phone number."""

    __tablename__ = "feedback"
    id: Mapped[int] = mapped_column(primary_key=True)
    role: Mapped[str] = mapped_column(String(50))
    page: Mapped[str] = mapped_column(String(300))
    rating: Mapped[int | None] = mapped_column(Integer)
    message: Mapped[str] = mapped_column(Text)


class AuditEvent(TimestampMixin, Base):
    """Minimal audit: rubric review/approve/new-version and PII access only (plan M14)."""

    __tablename__ = "audit_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor_role: Mapped[str] = mapped_column(String(50))
    action: Mapped[str] = mapped_column(String(100))
    entity_type: Mapped[str] = mapped_column(String(50))
    entity_id: Mapped[str] = mapped_column(String(50))


class CVClarification(TimestampMixin, Base):
    """Pre-interview "points to clarify" found by the AI in the REDACTED CV (timeline, unsupported claim,
    vague result, unclear personal role, inconsistency). Each item must carry at least one quote that
    passed the same quote-existence check as screening evidence; the question passes the Output Guardrail."""

    __tablename__ = "cv_clarifications"
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("screening_runs.id", ondelete="CASCADE"))
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"))
    issue_type: Mapped[str] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(Text)
    quotes: Mapped[list] = mapped_column(JSONB, default=list)
    question: Mapped[str] = mapped_column(Text)
    look_for: Mapped[str | None] = mapped_column(Text)
    guardrail_passed: Mapped[bool] = mapped_column(Boolean)
    guardrail_reason: Mapped[str | None] = mapped_column(Text)
    prompt_version: Mapped[str] = mapped_column(String(50))


class InterviewAnswer(TimestampMixin, Base):
    """Interviewer notes on one question (suggested question or clarification) and the AI evaluation.
    Notes are stored REDACTED. The AI only judges each answer signal with a verbatim quote from the notes
    (validated); the suggested rating is computed by Python; the final rating is the human's."""

    __tablename__ = "interview_answers"
    __table_args__ = (UniqueConstraint("candidate_id", "target_type", "target_id", name="uq_interview_answer_target"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("screening_runs.id", ondelete="CASCADE"))
    candidate_id: Mapped[str] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"))
    target_type: Mapped[str] = mapped_column(String(20))  # "question" | "clarification"
    target_id: Mapped[int] = mapped_column(Integer)
    notes: Mapped[str] = mapped_column(Text)
    signals: Mapped[list] = mapped_column(JSONB, default=list)
    follow_up: Mapped[str | None] = mapped_column(Text)
    suggested_rating: Mapped[int | None] = mapped_column(Integer)
    human_rating: Mapped[int | None] = mapped_column(Integer)
    rated_by_role: Mapped[str | None] = mapped_column(String(50))
    prompt_version: Mapped[str | None] = mapped_column(String(50))
    evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class JobDescription(TimestampMixin, Base):
    """Versions of a position's JD (BR02). jobs.raw_text mirrors the latest version."""

    __tablename__ = "job_descriptions"
    __table_args__ = (UniqueConstraint("job_id", "version", name="uq_jd_job_version"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    text: Mapped[str] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(20))  # upload | jd_agent | agent_revision | hr_edit | legacy
    note: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[str] = mapped_column(String(50))


# ---------------------------------------------------------------- Candidate Pool
class PoolCandidate(TimestampMixin, Base):
    """One person (Candidate). Status: incomplete | active | needs_review | restricted | archived."""

    __tablename__ = "pool_candidates"
    id: Mapped[int] = mapped_column(primary_key=True)
    status: Mapped[str] = mapped_column(String(20), default="incomplete", server_default="incomplete")
    # Latest normalized profile + its embedding, for matching.
    profile: Mapped[dict | None] = mapped_column(JSONB)
    embedding: Mapped[list | None] = mapped_column(JSONB)
    # Restricted on a valid request or by company policy: never matched, evaluated or contacted.
    restricted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    restricted_reason: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class PoolIdentity(Base):
    """HR-only PII of a person in the pool, used for identity resolution (email + phone)."""

    __tablename__ = "pool_identities"
    pool_candidate_id: Mapped[int] = mapped_column(ForeignKey("pool_candidates.id", ondelete="CASCADE"), primary_key=True)
    full_name: Mapped[str | None] = mapped_column(String(200))
    email: Mapped[str | None] = mapped_column(String(200))
    phone: Mapped[str | None] = mapped_column(String(50))


class CandidateDocumentRecord(TimestampMixin, Base):
    __tablename__ = "candidate_documents"
    id: Mapped[int] = mapped_column(primary_key=True)
    pool_candidate_id: Mapped[int] = mapped_column(ForeignKey("pool_candidates.id", ondelete="CASCADE"))
    source: Mapped[str | None] = mapped_column(String(200))  # where HR got the CV (email, job fair, referral...)


class CandidateDocumentVersion(TimestampMixin, Base):
    """One uploaded file. Status: uploaded | queued | processing | completed | needs_review | failed |
    restricted | deleted. A new CV never overwrites an old one (BR10)."""

    __tablename__ = "candidate_document_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("candidate_documents.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    file_path: Mapped[str | None] = mapped_column(Text)
    file_sha256: Mapped[str] = mapped_column(String(64))
    file_type: Mapped[str] = mapped_column(String(10))
    original_filename: Mapped[str | None] = mapped_column(String(300))  # identity data: HR only
    uploaded_by: Mapped[str | None] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(30), default="uploaded")
    segments: Mapped[list] = mapped_column(JSONB, default=list)
    injection_suspected: Mapped[bool] = mapped_column(Boolean, default=False)
    parse_warnings: Mapped[list] = mapped_column(JSONB, default=list)
    error: Mapped[str | None] = mapped_column(Text)
    # Personal attributes read by Python from the original CV text (gender, age, height, hometown, marital
    # status). Filled only when a position with special requirements checks this CV; HR-only, never sent to
    # the LLM. None = not read yet.
    protected_attributes: Mapped[dict | None] = mapped_column(JSONB)


class CVFileBlob(Base):
    """The original CV file, kept in the database so it survives a restart of a host without a persistent disk
    (Render free). The file on disk (`file_path`) is only a cache, rewritten from here when missing."""

    __tablename__ = "cv_file_blobs"
    version_id: Mapped[int] = mapped_column(ForeignKey("candidate_document_versions.id", ondelete="CASCADE"), primary_key=True)
    data: Mapped[bytes] = mapped_column(LargeBinary)


class CandidateProfileVersion(TimestampMixin, Base):
    """Normalized information extracted from one CV version, with its source and time (BR11)."""

    __tablename__ = "candidate_profile_versions"
    id: Mapped[int] = mapped_column(primary_key=True)
    pool_candidate_id: Mapped[int] = mapped_column(ForeignKey("pool_candidates.id", ondelete="CASCADE"))
    version: Mapped[int] = mapped_column(Integer)
    source_version_id: Mapped[int | None] = mapped_column(ForeignKey("candidate_document_versions.id", ondelete="SET NULL"))
    structured: Mapped[dict] = mapped_column(JSONB)
    created_by: Mapped[str] = mapped_column(String(50), default="candidate_intelligence")
    # Why HR corrected the extracted data (created_by = "hr"); audit trail.
    note: Mapped[str | None] = mapped_column(Text)
    # Items of the previous profile the new CV no longer mentions: {"skills": [...], "experience": [...],
    # "education": [...], "reviewed_by": str | None, "reviewed_at": iso | None}. Never deleted automatically.
    conflicts: Mapped[dict | None] = mapped_column(JSONB)


class CandidatePermission(TimestampMixin, Base):
    """LEGACY (no longer used: the per-CV permission workflow was removed; kept for history only).
    Data-processing permission history (latest row = current). status: pending | granted | declined |
    expired | revoked. scope: current_openings (positions open now) | talent_pool (also future positions)."""

    __tablename__ = "candidate_permissions"
    id: Mapped[int] = mapped_column(primary_key=True)
    pool_candidate_id: Mapped[int] = mapped_column(ForeignKey("pool_candidates.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(20))
    scope: Mapped[str | None] = mapped_column(String(30))
    method: Mapped[str | None] = mapped_column(String(100))
    evidence: Mapped[str | None] = mapped_column(Text)
    granted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    recorded_by: Mapped[str] = mapped_column(String(50))


class CandidateIdentityMatch(TimestampMixin, Base):
    """Two pool candidates that may be the same person. status: pending | merged | rejected."""

    __tablename__ = "candidate_identity_matches"
    id: Mapped[int] = mapped_column(primary_key=True)
    new_candidate_id: Mapped[int] = mapped_column(ForeignKey("pool_candidates.id", ondelete="CASCADE"))
    existing_candidate_id: Mapped[int] = mapped_column(ForeignKey("pool_candidates.id", ondelete="CASCADE"))
    signals: Mapped[list] = mapped_column(JSONB, default=list)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    resolved_by: Mapped[str | None] = mapped_column(String(50))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CandidateJobMatch(TimestampMixin, Base):
    """Candidate x Job (many-to-many). Not an application (BR08). Created only when HR selects the candidate
    from the pool for the position (selection_source = hr_selected). status: queued | matching | matched |
    not_matched | evaluation_pending | evaluating | evaluated | needs_hr_review | error | stale | removed."""

    __tablename__ = "candidate_job_matches"
    __table_args__ = (UniqueConstraint("pool_candidate_id", "job_id", name="uq_match_candidate_job"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    pool_candidate_id: Mapped[int] = mapped_column(ForeignKey("pool_candidates.id", ondelete="CASCADE"))
    job_id: Mapped[int] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(30), default="queued")
    origin: Mapped[str] = mapped_column(String(20), default="hr_selected")  # hr_selected | manual | (old: intake | rediscovery | legacy)
    # Who put the candidate on the position: HR from the pool (hr_selected); "system" for rows of the older,
    # automatic matching.
    selection_source: Mapped[str | None] = mapped_column(String(20))
    selected_by: Mapped[str | None] = mapped_column(String(30))
    selected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    similarity: Mapped[float | None] = mapped_column(Float)
    fit: Mapped[str | None] = mapped_column(String(10))  # good | partial | none
    reason: Mapped[str | None] = mapped_column(Text)
    quotes: Mapped[list] = mapped_column(JSONB, default=list)
    cv_version_id: Mapped[int | None] = mapped_column(ForeignKey("candidate_document_versions.id", ondelete="SET NULL"))
    rubric_id: Mapped[int | None] = mapped_column(ForeignKey("rubrics.id", ondelete="SET NULL"))
    run_id: Mapped[int | None] = mapped_column(ForeignKey("screening_runs.id", ondelete="SET NULL"))
    evaluation_id: Mapped[str | None] = mapped_column(ForeignKey("candidates.id", ondelete="SET NULL"))
    error: Mapped[str | None] = mapped_column(Text)
    # Result of the position's special requirements on this CV version (protected.check), apart from the
    # rubric score: {"result": pass|fail|unknown, "items": [...], "filtered": bool}. None = position has none.
    special_check: Mapped[dict | None] = mapped_column(JSONB)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class HRFeedback(TimestampMixin, Base):
    """HR agrees / disagrees with one evaluation (BR17). Never changes the rubric or the model (BR18)."""

    __tablename__ = "hr_feedback"
    id: Mapped[int] = mapped_column(primary_key=True)
    evaluation_id: Mapped[str] = mapped_column(ForeignKey("candidates.id", ondelete="CASCADE"))
    agree: Mapped[bool] = mapped_column(Boolean)
    reason: Mapped[str | None] = mapped_column(Text)
    # cv_missing_data | parsing_error | wrong_evidence | rubric_unsuitable | unreasonable_assessment | other
    reason_category: Mapped[str | None] = mapped_column(String(30))
    criterion_id: Mapped[str | None] = mapped_column(String(10))
    role: Mapped[str] = mapped_column(String(50))


class CandidateContact(TimestampMixin, Base):
    """Contact history; HR contacts the candidate outside the system (BR19). status: not_contacted |
    approved_to_contact | contacted | interested | not_interested | no_response."""

    __tablename__ = "candidate_contacts"
    id: Mapped[int] = mapped_column(primary_key=True)
    pool_candidate_id: Mapped[int] = mapped_column(ForeignKey("pool_candidates.id", ondelete="CASCADE"))
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="SET NULL"))
    status: Mapped[str] = mapped_column(String(30))
    channel: Mapped[str | None] = mapped_column(String(50))
    summary: Mapped[str | None] = mapped_column(Text)
    contacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    role: Mapped[str] = mapped_column(String(50))


# ---------------------------------------------------------------- orchestration
class WorkflowEvent(TimestampMixin, Base):
    """Business event handled by the Recruitment Orchestrator. status: pending | running | done | failed |
    skipped. `idempotency_key` stops the same event being processed twice."""

    __tablename__ = "workflow_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    type: Mapped[str] = mapped_column(String(50))
    entity_type: Mapped[str] = mapped_column(String(30))
    entity_id: Mapped[str] = mapped_column(String(50))
    payload: Mapped[dict] = mapped_column(JSONB, default=dict)
    idempotency_key: Mapped[str] = mapped_column(String(200), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text)
    result: Mapped[dict] = mapped_column(JSONB, default=dict)
    # When the current attempt started: a `running` event whose worker is gone (restart) is recovered.
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AgentRun(TimestampMixin, Base):
    """One run of one agent (input reference, output summary, duration, error). No PII."""

    __tablename__ = "agent_runs"
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int | None] = mapped_column(ForeignKey("workflow_events.id", ondelete="SET NULL"))
    agent: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="running")  # running | succeeded | failed
    input_ref: Mapped[str | None] = mapped_column(String(200))
    output_summary: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None] = mapped_column(Integer)


class AgentAction(TimestampMixin, Base):
    """What the agents did and why, and what humans did at the gates (one log, shown in the UI and used
    to count human interventions). No PII: entity ids and short Vietnamese summaries only."""

    __tablename__ = "agent_actions"
    id: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[str] = mapped_column(String(30))  # agent name ("jd_agent", "intake_agent") or a human role
    action: Mapped[str] = mapped_column(String(60))
    job_id: Mapped[int | None] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    entity_type: Mapped[str | None] = mapped_column(String(30))
    entity_id: Mapped[str | None] = mapped_column(String(50))
    summary: Mapped[str] = mapped_column(Text)
    detail: Mapped[dict] = mapped_column(JSONB, default=dict)
