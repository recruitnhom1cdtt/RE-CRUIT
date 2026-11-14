"""Internal tool registry (Tracker F30; Proposal §6 "Tool calls").

Tools are plain Python functions with typed input schemas. The workflow (not the model) decides
to call them; `call()` validates the input, executes, records a call log entry, and turns any
failure into a controlled `ToolError`. The model never executes code or touches the DB directly.

Registered: parse_document, validate_evidence, calculate_score, build_comparison,
generate_radar_data, retrieve_knowledge (empty until the reviewed knowledge base is ingested).
"""

import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from app.schemas.common import KnowledgeSource, RequirementStatus
from app.schemas.cv import CVSegment
from app.services import comparison, documents, scoring, validator


class ToolError(Exception):
    def __init__(self, tool: str, code: str, message: str):
        super().__init__(f"{tool}: {message}")
        self.tool, self.code = tool, code


class _In(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True, extra="forbid")


class ParseDocumentIn(_In):
    filename: str
    data: bytes


class ValidateEvidenceIn(_In):
    quote: str
    segments: list[CVSegment]


class CalculateScoreIn(_In):
    candidate_id: str
    rubric_id: int
    criteria: list[Any]
    competency_groups: list[str]
    statuses: dict[str, RequirementStatus]


class BuildComparisonIn(_In):
    candidates: list[Any]
    criteria: list[Any]


class GenerateRadarIn(_In):
    candidates: list[Any]
    competency_groups: list[str]


class RetrieveKnowledgeIn(_In):
    query: str
    source: KnowledgeSource | None = None
    k: int = 5


def _validate_evidence(i: ValidateEvidenceIn) -> dict:
    chk = validator.check_quote_existence(i.quote, i.segments)
    rule, reason = validator.rule_based_support(chk.quote) if chk.exists else (None, None)
    return {"check": chk, "rule_support": rule, "rule_reason": reason}


def _retrieve_knowledge(i: RetrieveKnowledgeIn) -> list[dict]:
    from app.rag.knowledge import retrieve  # returns [] until the knowledge base is ingested
    return retrieve(i.query, i.source, i.k)


@dataclass
class Tool:
    name: str
    input_model: type[_In]
    fn: Callable[[Any], Any]


REGISTRY: dict[str, Tool] = {
    t.name: t
    for t in [
        Tool("parse_document", ParseDocumentIn, lambda i: documents.parse_document(i.filename, i.data)),
        Tool("validate_evidence", ValidateEvidenceIn, _validate_evidence),
        Tool("calculate_score", CalculateScoreIn,
             lambda i: scoring.calculate_score(i.candidate_id, i.rubric_id, i.criteria, i.competency_groups, i.statuses)),
        Tool("retrieve_knowledge", RetrieveKnowledgeIn, _retrieve_knowledge),
        Tool("build_comparison", BuildComparisonIn, lambda i: comparison.build_comparison(i.candidates, i.criteria)),
        Tool("generate_radar_data", GenerateRadarIn,
             lambda i: comparison.generate_radar_data(i.candidates, i.competency_groups)),
    ]
}

def call_optional(name: str, default: Any, **kwargs: Any) -> Any:
    """For enrichment tools (e.g. retrieval): a failure must not break the main workflow."""
    try:
        return call(name, **kwargs)
    except ToolError:
        return default


# Lightweight call log (Langfuse will consume this in F31). No document content is logged.
CALL_LOG: list[dict] = []
_MAX_LOG = 500


def call(name: str, **kwargs: Any) -> Any:
    tool = REGISTRY.get(name)
    if tool is None:
        raise ToolError(name, "unknown_tool", "tool is not registered")
    try:
        payload = tool.input_model(**kwargs)
    except ValidationError as exc:
        raise ToolError(name, "invalid_input", f"{exc.error_count()} validation error(s)") from exc
    start = time.monotonic()
    ok = True
    try:
        return tool.fn(payload)
    except ToolError:
        ok = False
        raise
    except Exception as exc:
        ok = False
        raise ToolError(name, "execution_error", type(exc).__name__) from exc
    finally:
        CALL_LOG.append({"tool": name, "ok": ok, "ms": int((time.monotonic() - start) * 1000)})
        del CALL_LOG[:-_MAX_LOG]
