"""Shared enums. Values are invariants from PROJECT_CONTEXT §7 — do not rename or extend
without team confirmation."""

from enum import Enum


class RequirementStatus(str, Enum):
    """PROJECT_CONTEXT §7.1 — exactly four values."""

    supported = "supported"
    partial = "partial"
    missing = "missing"
    insufficient_information = "insufficient_information"


class ParseStatus(str, Enum):
    """Agent 2 processing status. `needs_review` is a warning flag, not a status."""

    parsed = "parsed"
    needs_ocr = "needs_ocr"
    parse_failed = "parse_failed"
    unreadable_file = "unreadable_file"


class ParseWarning(str, Enum):
    multi_column_suspected = "multi_column_suspected"
    needs_review = "needs_review"
    pii_redaction_uncertain = "pii_redaction_uncertain"
    injection_suspected = "injection_suspected"
    low_content = "low_content"  # very little readable text: HR should check the CV before trusting results


class RubricStatus(str, Enum):
    """PROJECT_CONTEXT §7.9 lifecycle: draft -> hr_reviewed -> approved_locked."""

    draft = "draft"
    hr_reviewed = "hr_reviewed"
    approved_locked = "approved_locked"


class Priority(str, Enum):
    must_have = "must_have"
    should_have = "should_have"
    nice_to_have = "nice_to_have"


class EvidenceType(str, Enum):
    work = "work"
    internship = "internship"
    course_project = "course_project"
    personal_project = "personal_project"
    competition = "competition"
    extracurricular = "extracurricular"
    certification = "certification"
    skill_list = "skill_list"
    other = "other"


class QuoteMatchType(str, Enum):
    exact = "exact"
    normalized = "normalized"
    fuzzy_located = "fuzzy_located"  # fuzzy only locates; never replaces Support Correctness
    not_found = "not_found"


class RunStatus(str, Enum):
    pending = "pending"
    running = "running"
    completed = "completed"
    failed = "failed"
    stopped = "stopped"


class KnowledgeSource(str, Enum):
    """PROJECT_CONTEXT §7.5 — only these three RAG sources."""

    skill_dictionary = "skill_dictionary"
    competency_framework = "competency_framework"
    interview_question_bank = "interview_question_bank"


# Contribution of each status to the criterion score (PROJECT_CONTEXT §7.2).
STATUS_CONTRIBUTION: dict[RequirementStatus, str] = {
    RequirementStatus.supported: "1.0",
    RequirementStatus.partial: "0.5",
    RequirementStatus.missing: "0",
    RequirementStatus.insufficient_information: "0",
}

CANDIDATE_ID_PATTERN = r"^CAND-\d{3,}$"
CRITERION_ID_PATTERN = r"^C\d{2,}$"
