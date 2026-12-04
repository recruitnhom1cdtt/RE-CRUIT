"""Shared LangGraph state (PROJECT_CONTEXT §6: one workflow, shared state)."""

import operator
from typing import Annotated, Any, TypedDict


class CVInput(TypedDict, total=False):
    file_path: str
    file_type: str  # "pdf" | "docx" | other (rejected by validation)
    original_filename: str
    candidate_id: str | None
    # RE:CRUIT 2.0: the evaluation belongs to a pool candidate's CV version and a match
    link: dict[str, Any]
    skip_structure: bool
    structured: dict[str, Any] | None


class CandidateResult(TypedDict, total=False):
    candidate_id: str
    parse_status: str
    parse_warnings: list[str]
    assessments: list[dict[str, Any]]
    score: dict[str, Any] | None
    error: str | None


class WorkflowState(TypedDict, total=False):
    job_id: int
    # Agent 1
    jd_text: str
    jd_analysis: dict[str, Any] | None
    rubric_proposal: dict[str, Any] | None
    llm_calls: Annotated[list[dict[str, Any]], operator.add]
    rubric_id: int | None
    run_id: int | None
    rubric_status: str | None
    stop_reason: str | None
    cv_inputs: list[CVInput]
    # Per-CV branches append here; reducer merges fan-out results.
    candidates: Annotated[list[CandidateResult], operator.add]
    comparison: list[dict[str, Any]]
    radar: dict[str, Any] | None
    questions: list[dict[str, Any]]


class CVBranchState(TypedDict, total=False):
    """State for one CV branch. Errors stay inside the branch (one bad CV never crashes the run)."""

    rubric_id: int
    run_id: int | None
    cv: CVInput
    candidate: CandidateResult
