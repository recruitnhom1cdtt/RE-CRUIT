"""Agent 2 – CV Parsing (Tracker F10–F13).

parse_document -> (only if parsed) identity read by rules (for the HR-only identity table) -> injection
heuristic -> LLM structuring on the CV text as written (no redaction since 05/12/2026).
"""

from dataclasses import dataclass, field

from app.agents.prompts import load_prompt
from app.schemas.common import ParseStatus, ParseWarning
from app.schemas.cv import CVSegment, CVStructured, ParseResult
from app import tools
from app.services.llm import DocumentBlock, LLMCallMeta, StructuredLLM
from app.services.pii import extract_identity, injection_suspected

STRUCTURE_PROMPT = ("structure_cv", "v1")
# Shortest real sample CV is ~600 characters; below this the CV is unusually thin.
LOW_CONTENT_CHARS = 400


@dataclass
class CVParseOutcome:
    parse: ParseResult
    segments: list[CVSegment] = field(default_factory=list)
    identity: dict = field(default_factory=dict)
    structured: CVStructured | None = None
    injection: bool = False
    warnings: list[ParseWarning] = field(default_factory=list)
    llm_meta: LLMCallMeta | None = None
    error: str | None = None


def segments_for_llm(segments: list[CVSegment]) -> str:
    return "\n".join(f"[{s.segment_id}] {s.text}" for s in segments)


def structure_cv(llm: StructuredLLM, segments: list[CVSegment]) -> tuple[CVStructured, LLMCallMeta]:
    name, version = STRUCTURE_PROMPT
    return llm.generate(
        schema=CVStructured,
        system_instruction=load_prompt(name, version),
        task="Trích xuất CV sau thành JSON theo schema.",
        documents=[DocumentBlock("cv", segments_for_llm(segments))],
        prompt_name=name,
        prompt_version=version,
    )


def process_cv(llm: StructuredLLM | None, filename: str, data: bytes) -> CVParseOutcome:
    parse = tools.call("parse_document", filename=filename, data=data)
    if parse.status != ParseStatus.parsed:
        return CVParseOutcome(parse=parse, warnings=list(parse.warnings))

    identity = extract_identity(parse.segments, hints=[filename])
    warnings = list(dict.fromkeys(parse.warnings))
    injection = injection_suspected(parse.segments)
    if injection:
        warnings.append(ParseWarning.injection_suspected)
    # Very short CVs (or layouts that extract poorly) still get screened, but HR is told to check them:
    # "missing" on a thin CV may just mean the text was not extracted.
    if sum(len(s.text) for s in parse.segments) < LOW_CONTENT_CHARS:
        warnings += [w for w in (ParseWarning.low_content, ParseWarning.needs_review) if w not in warnings]

    outcome = CVParseOutcome(parse=parse, segments=list(parse.segments), identity=identity, injection=injection,
                             warnings=warnings)
    if llm is not None:
        try:
            outcome.structured, outcome.llm_meta = structure_cv(llm, outcome.segments)
        except Exception as exc:  # structuring is helpful but not required for evidence matching
            outcome.error = f"structure_failed:{type(exc).__name__}"
    return outcome
