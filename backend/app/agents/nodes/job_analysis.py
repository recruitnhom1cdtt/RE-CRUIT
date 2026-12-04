"""Agent 1 – Job Analysis (Tracker F07, F08).

LLM proposes; Python decides structure: criterion IDs, default weights (Must≈60 / Should≈30 /
Nice≈10, PROJECT_CONTEXT §8), weight normalisation, intern evidence rules, and schema checks.
"""

from decimal import ROUND_HALF_UP, Decimal

from pydantic import BaseModel, Field, ValidationError

from app.agents.prompts import load_prompt
from app.core.config import get_settings
from app.schemas.common import EvidenceType, Priority
from app.schemas.jd import JDAnalysis
from app.schemas.rubric import LevelDescriptors, RubricCriterion, RubricDraft
from app.services.llm import DocumentBlock, LLMCallMeta, LLMError, StructuredLLM
from app.services.normalization import verify_jd_source

ANALYSIS_PROMPT = ("job_analysis", "v1")
# v2: each criterion cites its JD requirement verbatim (traceability) + Vietnamese sentence case.
# v3 (trial feedback 19/11): one competency per criterion (no "A hoặc B" descriptors); must-have
# descriptors must not require nice-to-have extras such as links; tools used in a project count as met.
RUBRIC_PROMPT = ("propose_rubric", "v3")

DEFAULT_PRIORITY_SHARE = {Priority.must_have: 60, Priority.should_have: 30, Priority.nice_to_have: 10}
EARLY_CAREER = {"intern", "fresher"}
EARLY_CAREER_EVIDENCE = [
    EvidenceType.course_project,
    EvidenceType.personal_project,
    EvidenceType.competition,
    EvidenceType.extracurricular,
    EvidenceType.internship,
]


# ---- LLM-facing schemas (kept simple: Gemini response_schema supports a subset of JSON Schema)


class LLMCriterion(BaseModel):
    name: str
    description: str
    priority: Priority
    competency_group: str
    supported_descriptor: str
    partial_descriptor: str
    accepted_evidence_types: list[EvidenceType] = []
    jd_requirement: str = Field(description="Verbatim excerpt of the JD requirement this criterion comes from")


class ExcludedRequirement(BaseModel):
    requirement: str
    reason: str


class LLMRubricProposal(BaseModel):
    competency_groups: list[str]
    criteria: list[LLMCriterion]
    excluded_requirements: list[ExcludedRequirement] = []
    rationale: str = ""


class RubricProposal(BaseModel):
    draft: RubricDraft
    excluded_requirements: list[ExcludedRequirement] = []


# ---- Python post-processing --------------------------------------------------------------


def _round2(x: Decimal) -> Decimal:
    return x.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def normalize_weights(raw: list[float]) -> list[float]:
    """Scale to sum exactly 100.00 (2 decimals); rounding remainder goes to the largest weight."""
    if not raw or any(w <= 0 for w in raw):
        raise ValueError("weights must be positive")
    total = sum(Decimal(str(w)) for w in raw)
    scaled = [_round2(Decimal(str(w)) * 100 / total) for w in raw]
    diff = Decimal("100.00") - sum(scaled)
    if diff:
        i = max(range(len(scaled)), key=lambda k: scaled[k])
        scaled[i] += diff
    return [float(x) for x in scaled]


def default_weights(priorities: list[Priority]) -> list[float]:
    """Split each priority's share evenly among its criteria; shares of absent priorities are
    redistributed by normalisation."""
    counts = {p: priorities.count(p) for p in Priority}
    raw = [DEFAULT_PRIORITY_SHARE[p] / counts[p] for p in priorities]
    return normalize_weights(raw)


def build_draft(proposal: LLMRubricProposal, seniority: str | None, jd_text: str = "") -> RubricProposal:
    # Protected attributes are never criteria, whatever the JD or the model said (services/protected.py).
    from app.services.protected import mentions_protected

    blocked = [c for c in proposal.criteria
               if mentions_protected(f"{c.name} {c.description} {c.jd_requirement} {c.supported_descriptor}")]
    if blocked:
        proposal = proposal.model_copy(update={
            "criteria": [c for c in proposal.criteria if c not in blocked],
            "excluded_requirements": list(proposal.excluded_requirements) + [
                ExcludedRequirement(requirement=c.jd_requirement or c.name,
                                    reason="Thuộc tính được bảo vệ (giới tính, tuổi, ngoại hình, quê quán, hôn nhân): "
                                           "AI không dùng để chấm hay lọc CV.") for c in blocked]})
    groups: list[str] = []
    for g in proposal.competency_groups:
        g = g.strip()
        if g and g not in groups:
            groups.append(g)
    used = [g for g in groups if any(c.competency_group.strip() == g for c in proposal.criteria)]

    weights = default_weights([c.priority for c in proposal.criteria])
    early = (seniority or "").lower() in EARLY_CAREER
    criteria = []
    for i, (c, w) in enumerate(zip(proposal.criteria, weights), start=1):
        evidence = list(dict.fromkeys(c.accepted_evidence_types))
        if early:
            evidence += [e for e in EARLY_CAREER_EVIDENCE if e not in evidence]
        criteria.append(
            RubricCriterion(
                criterion_id=f"C{i:02d}",
                name=c.name.strip(),
                description=c.description.strip(),
                priority=c.priority,
                weight_raw=w,
                weight_normalized=w,
                competency_group=c.competency_group.strip(),
                level_descriptors=LevelDescriptors(supported=c.supported_descriptor, partial=c.partial_descriptor),
                accepted_evidence_types=evidence,
                jd_source=c.jd_requirement.strip()[:500] or None,
                jd_source_verified=verify_jd_source(c.jd_requirement, jd_text),
            )
        )
    draft = RubricDraft(competency_groups=used, criteria=criteria, rationale=proposal.rationale or None)
    return RubricProposal(draft=draft, excluded_requirements=proposal.excluded_requirements)


# ---- Nodes ---------------------------------------------------------------------------------


def analyze_jd(llm: StructuredLLM, jd_text: str) -> tuple[JDAnalysis, LLMCallMeta]:
    name, version = ANALYSIS_PROMPT
    return llm.generate(
        schema=JDAnalysis,
        system_instruction=load_prompt(name, version),
        task="Phân tích JD sau và trả về JSON theo schema.",
        documents=[DocumentBlock("jd", jd_text)],
        prompt_name=name,
        prompt_version=version,
    )


def propose_rubric(
    llm: StructuredLLM, jd_text: str, analysis: JDAnalysis, knowledge: list[str] | None = None
) -> tuple[RubricProposal, list[LLMCallMeta]]:
    """Calls the LLM, then validates in Python. Structural errors (e.g. 3 groups) are fed back
    for a bounded number of retries (SCHEMA_MAX_RETRY)."""
    name, version = RUBRIC_PROMPT
    docs = [DocumentBlock("jd_analysis", analysis.model_dump_json(indent=1)), DocumentBlock("jd", jd_text)]
    docs += [DocumentBlock("knowledge", k) for k in knowledge or []]
    task = "Đề xuất rubric cho JD này và trả về JSON theo schema."
    metas: list[LLMCallMeta] = []
    last_error = ""
    for _ in range(get_settings().schema_max_retry + 1):
        attempt_task = task if not last_error else f"{task}\nLần trước rubric không hợp lệ: {last_error}. Hãy sửa lỗi này."
        raw, meta = llm.generate(LLMRubricProposal, load_prompt(name, version), attempt_task, docs, name, version)
        metas.append(meta)
        try:
            return build_draft(raw, analysis.seniority, jd_text), metas
        except (ValidationError, ValueError) as exc:
            last_error = str(exc).splitlines()[0][:300] if not isinstance(exc, ValidationError) else "; ".join(
                e["msg"] for e in exc.errors()
            )[:300]
    raise LLMError("rubric_invalid", f"Không tạo được rubric hợp lệ: {last_error}")
