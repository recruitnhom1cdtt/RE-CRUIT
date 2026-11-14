"""Agent 3 – CV Screening & Evidence Evaluation (Tracker F14–F20; PROJECT_CONTEXT §7.1–7.3).

Bounded retrieval–verification loop per CV:
  round 1: LLM judges ALL criteria (status + verbatim quotes)
  validate: L1 quote existence (deterministic) -> L2 rules -> L2 LLM verifier (batched)
  rounds 2..1+N: re-evaluate ONLY the criteria whose supported/partial claim failed, with feedback
  after N=EVIDENCE_MAX_RETRY retries: downgrade to insufficient_information (related text found)
  or missing (nothing found). Never loops beyond 1+N rounds.
Final scores come from Python (`calculate_score`), never from the LLM.
"""

import json
from dataclasses import dataclass, field
from enum import Enum

from pydantic import BaseModel

from app.agents.nodes.cv_parsing import segments_for_llm
from app.agents.prompts import load_prompt
from app.core.config import get_settings
from app.schemas.common import Priority, QuoteMatchType, RequirementStatus
from app.schemas.cv import CVSegment
from app.schemas.evidence import CriterionAssessment, Evidence
from app.schemas.scoring import CandidateScore
from app.services.llm import DocumentBlock, LLMCallMeta, StructuredLLM
from app import tools
from app.services.scoring import ScoringCriterion

SCREEN_PROMPT = ("screen_cv", "v1")
VERIFY_PROMPT = ("verify_support", "v1")

S = RequirementStatus
_RANK = {S.supported: 2, S.partial: 1}


# ---- LLM-facing schemas ---------------------------------------------------------------------


class LLMQuoteOut(BaseModel):
    quote: str
    segment_id: str | None = None


class LLMJudgementOut(BaseModel):
    criterion_id: str
    status: RequirementStatus
    quotes: list[LLMQuoteOut] = []
    rationale: str = ""


class LLMScreeningOut(BaseModel):
    judgements: list[LLMJudgementOut]


class SupportLevel(str, Enum):
    supports = "supports"
    partially_supports = "partially_supports"
    does_not_support = "does_not_support"


class LLMVerdict(BaseModel):
    item_id: str
    support: SupportLevel
    reason: str = ""


class LLMVerifyOut(BaseModel):
    verdicts: list[LLMVerdict]


# ---- Inputs / outputs -----------------------------------------------------------------------


@dataclass(frozen=True)
class ScreeningCriterion:
    criterion_id: str
    name: str
    description: str
    priority: Priority
    weight_normalized: float
    competency_group: str
    supported_descriptor: str
    partial_descriptor: str
    accepted_evidence_types: tuple[str, ...] = ()


@dataclass
class CVScreeningOutcome:
    assessments: list[CriterionAssessment]
    score: CandidateScore
    llm_calls: list[LLMCallMeta] = field(default_factory=list)


@dataclass
class _Draft:
    evidence: list[Evidence]
    support_levels: list[SupportLevel | None]
    llm_status: RequirementStatus
    rationale: str


def _rubric_doc(criteria: list[ScreeningCriterion], feedback: dict[str, str] | None = None) -> str:
    items = []
    for c in criteria:
        item = {
            "criterion_id": c.criterion_id, "name": c.name, "description": c.description,
            "priority": c.priority.value, "supported": c.supported_descriptor, "partial": c.partial_descriptor,
            "accepted_evidence_types": list(c.accepted_evidence_types),
        }
        if feedback and c.criterion_id in feedback:
            item["feedback_from_validator"] = feedback[c.criterion_id]
        items.append(item)
    return json.dumps(items, ensure_ascii=False, indent=1)


def _ask_screening(llm, criteria, segments, feedback) -> tuple[LLMScreeningOut, LLMCallMeta]:
    name, version = SCREEN_PROMPT
    task = "Đánh giá CV theo từng tiêu chí trong rubric và trả về JSON theo schema."
    if feedback:
        task += (" Đây là lượt đánh giá lại: các tiêu chí dưới đây có trích dẫn trước đó KHÔNG vượt qua bộ kiểm chứng"
                 " (xem `feedback_from_validator`). Hãy tìm lại bằng chứng chép nguyên văn từ CV; nếu không có bằng"
                 " chứng thực sự thì chọn insufficient_information hoặc missing.")
    return llm.generate(LLMScreeningOut, load_prompt(name, version), task,
                        [DocumentBlock("rubric", _rubric_doc(criteria, feedback)), DocumentBlock("cv", segments_for_llm(segments))],
                        name, version)


def _ask_verifier(llm, items: list[dict]) -> tuple[dict[str, LLMVerdict], LLMCallMeta | None]:
    if not items:
        return {}, None
    name, version = VERIFY_PROMPT
    out, meta = llm.generate(LLMVerifyOut, load_prompt(name, version),
                             "Kiểm chứng từng mục và trả về JSON theo schema.",
                             [DocumentBlock("evidence_items", json.dumps(items, ensure_ascii=False, indent=1))],
                             name, version)
    return {v.item_id: v for v in out.verdicts}, meta


def _build_evidence(j: LLMJudgementOut, segments: list[CVSegment], retry: int) -> tuple[list[Evidence], list[bool | None]]:
    settings = get_settings()
    evidence, rule_results = [], []
    for q in j.quotes[: settings.max_quotes_per_criterion]:
        if len(q.quote) > settings.max_quote_chars:
            evidence.append(Evidence(quote=q.quote[: settings.max_quote_chars], quote_exists=False,
                                     match_type=QuoteMatchType.not_found, support_correct=False,
                                     support_reason="Trích dẫn dài quá giới hạn 300 ký tự.", retry_count=retry))
            rule_results.append(False)
            continue
        res = tools.call("validate_evidence", quote=q.quote, segments=segments)
        chk = res["check"]
        ev = Evidence(quote=chk.quote[: settings.max_quote_chars], segment_id=chk.segment_id, page=chk.page,
                      paragraph=chk.paragraph, char_start=chk.char_start, char_end=chk.char_end,
                      quote_exists=chk.exists, match_type=chk.match_type, retry_count=retry)
        if not chk.exists:
            ev.support_reason = "Trích dẫn không tồn tại trong CV."
            rule_results.append(False)
        else:
            verdict, reason = res["rule_support"], res["rule_reason"]
            if verdict is False:
                ev.support_correct, ev.support_reason = False, reason
            rule_results.append(verdict)
        evidence.append(ev)
    return evidence, rule_results


def screen_candidate(
    llm: StructuredLLM,
    candidate_id: str,
    rubric_id: int,
    criteria: list[ScreeningCriterion],
    competency_groups: list[str],
    segments: list[CVSegment],
) -> CVScreeningOutcome:
    max_rounds = get_settings().evidence_max_retry + 1
    by_id = {c.criterion_id: c for c in criteria}
    pending = [c.criterion_id for c in criteria]
    attempts = {cid: 0 for cid in pending}
    final: dict[str, CriterionAssessment] = {}
    last: dict[str, _Draft] = {}
    ever_found: dict[str, bool] = {cid: False for cid in pending}
    feedback: dict[str, str] = {}
    metas: list[LLMCallMeta] = []

    for rnd in range(max_rounds):
        round_criteria = [by_id[c] for c in pending]
        out, meta = _ask_screening(llm, round_criteria, segments, feedback if rnd else None)
        metas.append(meta)
        judgements: dict[str, LLMJudgementOut] = {}
        for j in out.judgements:
            if j.criterion_id in by_id and j.criterion_id in pending and j.criterion_id not in judgements:
                judgements[j.criterion_id] = j

        # Build evidence + collect L2 items for claimed supported/partial
        verify_items, drafts = [], {}
        for cid in pending:
            attempts[cid] += 1
            j = judgements.get(cid)
            if j is None:
                continue
            evidence, rules = _build_evidence(j, segments, retry=attempts[cid] - 1)
            ever_found[cid] = ever_found[cid] or any(e.quote_exists for e in evidence)
            drafts[cid] = _Draft(evidence, [None] * len(evidence), j.status, j.rationale)
            if j.status in _RANK:
                c = by_id[cid]
                for k, (ev, rule) in enumerate(zip(evidence, rules)):
                    if ev.quote_exists and rule is None:
                        verify_items.append({"item_id": f"{cid}#{k}",
                                             "criterion": f"{c.name}: {c.description} (Đáp ứng đầy đủ: {c.supported_descriptor})",
                                             "quote": ev.quote})

        verdicts, vmeta = _ask_verifier(llm, verify_items)
        if vmeta:
            metas.append(vmeta)
        # Accept verdicts ONLY for items we actually sent (quote exists, not rejected by rules).
        # A verifier answer for any other id (e.g. hallucinated) is ignored.
        sent_ids = {i["item_id"] for i in verify_items}
        verdicts = {k: v for k, v in verdicts.items() if k in sent_ids}

        feedback = {}
        for cid in pending:
            d = drafts.get(cid)
            if d is None:
                feedback[cid] = "Lượt trước không có đánh giá cho tiêu chí này."
                continue
            last[cid] = d
            if d.llm_status not in _RANK:
                final[cid] = CriterionAssessment(candidate_id=candidate_id, criterion_id=cid, status=d.llm_status,
                                                 evidence=d.evidence, rationale=d.rationale, attempts=attempts[cid])
                continue
            best = 0
            for k, ev in enumerate(d.evidence):
                v = verdicts.get(f"{cid}#{k}")
                if v is None:
                    if ev.quote_exists and ev.support_correct is None:
                        ev.support_correct, ev.support_reason = False, "Không có kết quả kiểm chứng."
                    continue
                ev.support_correct = v.support != SupportLevel.does_not_support
                ev.support_reason = v.reason
                if v.support == SupportLevel.supports:
                    best = max(best, 2)
                elif v.support == SupportLevel.partially_supports:
                    best = max(best, 1)
            if best:
                status = d.llm_status if _RANK[d.llm_status] <= best else S.partial
                lowered = status != d.llm_status
                final[cid] = CriterionAssessment(
                    candidate_id=candidate_id, criterion_id=cid, status=status, evidence=d.evidence,
                    rationale=d.rationale, attempts=attempts[cid], downgraded=lowered,
                    downgrade_reason="Bộ kiểm chứng đánh giá bằng chứng chỉ đáp ứng một phần." if lowered else None,
                )
            else:
                reasons = "; ".join(f'"{e.quote[:80]}": {e.support_reason}' for e in d.evidence) or "không có trích dẫn"
                feedback[cid] = f"Trích dẫn bị bác: {reasons}"

        pending = [c for c in pending if c not in final]
        if not pending:
            break

    # Retries exhausted -> downgrade (PROJECT_CONTEXT §7.3)
    for cid in pending:
        d = last.get(cid)
        status = S.insufficient_information if ever_found[cid] else S.missing
        final[cid] = CriterionAssessment(
            candidate_id=candidate_id, criterion_id=cid, status=status, evidence=d.evidence if d else [],
            rationale=d.rationale if d else "", attempts=attempts[cid], downgraded=True,
            downgrade_reason=(f"Bằng chứng không vượt qua kiểm chứng sau {attempts[cid]} lượt đánh giá."
                              if d else "Mô hình không trả về đánh giá cho tiêu chí này."),
        )

    assessments = [final[c.criterion_id] for c in criteria]
    score = tools.call(
        "calculate_score", candidate_id=candidate_id, rubric_id=rubric_id,
        criteria=[ScoringCriterion(c.criterion_id, c.priority, c.weight_normalized, c.competency_group) for c in criteria],
        competency_groups=competency_groups,
        statuses={a.criterion_id: a.status for a in assessments},
    )
    return CVScreeningOutcome(assessments=assessments, score=score, llm_calls=metas)
