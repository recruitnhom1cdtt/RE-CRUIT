"""CV routing agent: one CV in, the agent proposes which open position to screen it against.

"AI proposes, system verifies, human decides" applies here too:
1. The CV is parsed and its PII redacted by rules (Agent 2) before anything else; only redacted text is
   embedded or sent to the LLM.
2. Candidate positions = jobs that are not archived and have a LOCKED rubric (screening is impossible
   otherwise). Each position is described by its role title and its locked criteria.
3. Stage 1 (cheap, deterministic given the embeddings): cosine similarity between the CV and every
   position; falls back to keyword overlap when embeddings are unavailable.
4. Stage 2 (one LLM call): the agent picks the fitting positions among the top-k (zero, one or several),
   each with a reason and verbatim CV quotes. Quotes are checked with the screening quote-existence check; unverifiable quotes are dropped
   and a "good" fit without any verified quote is lowered to "partial".
5. What happens next (evaluate, wait for HR) is decided by Python in services/matching.py, not by the model.
"""

import math
import re
from typing import Literal

from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.nodes.cv_parsing import segments_for_llm
from app.agents.prompts import load_prompt
from app.core.errors import AppError
from app.db.models import JDAnalysisRecord, Job, Rubric, RubricCriterionRecord
from app.schemas.common import Priority, RubricStatus
from app.schemas.cv import CVSegment
from app.services.llm import DocumentBlock, StructuredLLM
from app.services.normalization import normalize_for_match
from app.services.validator import check_quote_existence

ROUTE_PROMPT = ("route_cv", "v2")  # v2: a CV may fit several positions (or none)
TOP_K = 3
MAX_MATCHES = 2  # positions a CV is screened for automatically
MAX_QUOTES = 3
EMBED_CHARS = 8000  # keeps one CV well inside the embedding model's input limit


# ---------------------------------------------------------------- LLM schema
class RouteQuote(BaseModel):
    segment_id: str = ""
    quote: str = Field(max_length=600)


class RouteMatch(BaseModel):
    job_id: int
    fit: Literal["good", "partial"]
    reason: str
    quotes: list[RouteQuote] = []


class RouteDecision(BaseModel):
    matches: list[RouteMatch] = []
    summary: str = ""


# ---------------------------------------------------------------- positions
def _title(db: Session, job: Job) -> str:
    if job.custom_title and "?" not in job.custom_title:
        return job.custom_title
    analysis = db.execute(select(JDAnalysisRecord.analysis).where(JDAnalysisRecord.job_id == job.id)
                          .order_by(JDAnalysisRecord.id.desc())).scalars().first()
    return str((analysis or {}).get("title") or job.custom_title or job.title).strip()


def open_positions(db: Session, only_job_ids: list[int] | None = None) -> list[dict]:
    """Open positions (BR01: only status `open` takes part in matching) with their latest locked rubric,
    as routing profiles."""
    out = []
    stmt = select(Job).where(Job.archived.is_(False), Job.status == "open").order_by(Job.id)
    if only_job_ids is not None:
        stmt = stmt.where(Job.id.in_(only_job_ids))
    for job in db.execute(stmt).scalars():
        rubric = db.execute(select(Rubric).where(Rubric.job_id == job.id,
                                                 Rubric.status == RubricStatus.approved_locked)
                            .order_by(Rubric.version.desc())).scalars().first()
        if rubric is None:
            continue
        crits = db.execute(select(RubricCriterionRecord).where(RubricCriterionRecord.rubric_id == rubric.id)
                           .order_by(RubricCriterionRecord.order_index)).scalars().all()
        title = _title(db, job)
        lines = [f"- [{'bắt buộc' if c.priority == Priority.must_have else c.priority.value}] {c.name}: {c.description}"
                 for c in crits]
        out.append({"job_id": job.id, "rubric_id": rubric.id, "title": title,
                    "profile": f"Vị trí: {title}\nTiêu chí:\n" + "\n".join(lines)})
    return out


# ---------------------------------------------------------------- stage 1: similarity
def _cosine(a: list[float], b: list[float]) -> float:
    na, nb = math.sqrt(sum(x * x for x in a)), math.sqrt(sum(x * x for x in b))
    return sum(x * y for x, y in zip(a, b)) / (na * nb) if na and nb else 0.0


_WORD = re.compile(r"[\w+#.]{3,}", re.UNICODE)


def _keyword_overlap(cv: str, profile: str) -> float:
    a, b = set(_WORD.findall(normalize_for_match(cv))), set(_WORD.findall(normalize_for_match(profile)))
    return len(a & b) / len(b) if b else 0.0


# Position profiles change only when a new rubric is locked, so their vectors are cached in-process
# (keyed by the profile text): each routing request then embeds just the CV.
_profile_vectors: dict[str, list[float]] = {}


def _profile_vecs(embedder, positions: list[dict]) -> list[list[float]]:
    texts = [p["profile"][:EMBED_CHARS] for p in positions]
    missing = [t for t in dict.fromkeys(texts) if t not in _profile_vectors]
    if missing:
        _profile_vectors.update(zip(missing, embedder.embed(missing)))
    return [_profile_vectors[t] for t in texts]


def rank_positions(cv_text: str, positions: list[dict], embedder=None,
                   cv_vec: list[float] | None = None) -> tuple[list[dict], str, list[float] | None]:
    """Positions sorted by similarity to the CV. Returns (ranking, method, cv_vector). A stored CV vector can be
    passed in (re-ranking an old CV when a new position opens costs no embedding call)."""
    method = "keyword"
    scores: list[float] | None = None
    if embedder is not None or cv_vec is not None:
        try:
            pvecs = _profile_vecs(embedder, positions)
            if cv_vec is None:
                cv_vec = embedder.embed([cv_text[:EMBED_CHARS]])[0]
            scores = [_cosine(cv_vec, v) for v in pvecs]
            method = "embedding"
        except Exception:  # quota / network: degrade to the deterministic fallback
            scores = None
    if scores is None:
        scores = [_keyword_overlap(cv_text, p["profile"]) for p in positions]
    ranked = [{**p, "similarity": round(s, 4)} for p, s in zip(positions, scores)]
    ranked.sort(key=lambda r: (-r["similarity"], r["job_id"]))
    return ranked, method, (cv_vec if method == "embedding" else None)


# ---------------------------------------------------------------- stage 2: agent decision
def decide(llm: StructuredLLM, segments: list[CVSegment], shortlist: list[dict]) -> dict:
    """The agent's proposal, checked by Python: positions outside the shortlist are rejected, quotes must
    exist in the CV, and a "good" fit without any verified quote is lowered to "partial"."""
    name, version = ROUTE_PROMPT
    positions = "\n\n".join(f"Mã vị trí: {p['job_id']}\n{p['profile']}" for p in shortlist)
    decision, meta = llm.generate(
        schema=RouteDecision,
        system_instruction=load_prompt(name, version),
        task="Xác định các vị trí phù hợp cho CV đã ẩn danh dưới đây trong số các vị trí được liệt kê.",
        documents=[DocumentBlock("rubric", positions), DocumentBlock("cv", segments_for_llm(segments))],
        prompt_name=name,
        prompt_version=version,
    )
    allowed = {p["job_id"]: p for p in shortlist}
    notes, matches, seen = [], [], set()
    for m in decision.matches:
        if m.job_id not in allowed:
            notes.append(f"AI chọn mã vị trí {m.job_id} không có trong danh sách; bị bỏ.")
            continue
        if m.job_id in seen:
            continue
        seen.add(m.job_id)
        quotes = []
        for q in m.quotes[:MAX_QUOTES]:
            check = check_quote_existence(q.quote, segments)
            if check.exists:
                quotes.append({"quote": check.quote, "segment_id": check.segment_id,
                               "match_type": check.match_type.value})
        rejected = min(len(m.quotes), MAX_QUOTES) - len(quotes)
        p = allowed[m.job_id]
        if rejected:
            notes.append(f"{p['title']}: {rejected} trích dẫn không tìm thấy trong CV đã bị loại.")
        fit = m.fit
        if fit == "good" and not quotes:
            fit = "partial"
            notes.append(f"{p['title']}: không có trích dẫn kiểm chứng được nên hạ xuống 'phù hợp một phần'.")
        matches.append({"job_id": m.job_id, "rubric_id": p["rubric_id"], "title": p["title"], "fit": fit,
                        "reason": m.reason, "quotes": quotes})
    matches.sort(key=lambda x: (x["fit"] != "good", [s["job_id"] for s in shortlist].index(x["job_id"])))
    return {"matches": matches, "summary": decision.summary, "notes": notes, "model": meta.model,
            "prompt_version": f"{name}_{version}"}


def route_segments(db: Session, segments: list[CVSegment], llm: StructuredLLM | None, embedder=None,
                   top_k: int | None = None, cv_vec: list[float] | None = None,
                   only_job_ids: list[int] | None = None) -> dict:
    """Matching on an already redacted CV (Candidate Matching Agent; also used by evals/routing_eval.py)."""
    positions = open_positions(db, only_job_ids)
    if not positions:
        raise AppError("no_open_positions", "Chưa có vị trí nào đang mở để đối sánh.", 409)
    cv_text = "\n".join(s.text for s in segments)
    ranking, method, vec = rank_positions(cv_text, positions, embedder, cv_vec)
    shortlist = ranking[: top_k or TOP_K]
    decision = decide(llm, segments, shortlist) if llm is not None else None
    return {
        "ranking": [{k: r[k] for k in ("job_id", "rubric_id", "title", "similarity")} for r in ranking],
        "shortlist": [r["job_id"] for r in shortlist],
        "similarity_method": method,
        "decision": decision,
        "cv_vector": vec,
    }
