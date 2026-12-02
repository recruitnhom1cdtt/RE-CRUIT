"""Evaluation of the CV routing agent (one CV -> which open position).

Ground truth: the position each benchmark CV was written for / submitted to = the job of the screening
run it was scored in (runs used by the 28/11 human-labelled benchmark). CVs are read from the stored,
already REDACTED segments (cv_documents), so no raw CV is needed and no PII reaches the models.
The candidate pool is every non-archived position with a locked rubric (11 in the evaluation DB),
including near-duplicates (two BA-intern JDs in Vietnamese/English, a demo BA JD, a BA & Data JD).

Reports: stage 1 (embedding similarity) top-1 / top-3 accuracy, and stage 2 (agent decision) top-1
accuracy, with Wilson 95% intervals. LLM decisions are cached so a run stopped by the daily Gemini
quota can be resumed.

Usage: python evals/routing_eval.py [--no-llm]
"""

import argparse
import json
import math
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

EVAL_RUNS = [8, 9, 10, 11, 12, 16, 17, 18, 19, 21, 22, 23]
CACHE = ROOT / "evals" / "reports" / "routing_cache.json"
EMB_CACHE = ROOT / "evals" / "reports" / "routing_embedding_cache.json"


def embed_cached(emb, texts: list[str]) -> list[list[float]]:
    """Embeds in small batches, waiting out the free tier's per-minute token limit. Vectors (no text) are
    cached by SHA-256 of the text so reruns cost nothing."""
    import hashlib
    import time
    cache = json.loads(EMB_CACHE.read_text(encoding="utf-8")) if EMB_CACHE.exists() else {}
    keys = [hashlib.sha256(t.encode()).hexdigest() for t in texts]
    todo = [i for i, k in enumerate(keys) if k not in cache]
    for b in range(0, len(todo), 4):
        idx = todo[b:b + 4]
        for attempt in range(6):
            try:
                vecs = emb.embed([texts[i] for i in idx])
                break
            except Exception as exc:
                if "429" not in str(exc) or attempt == 5:
                    raise
                time.sleep(40)
        cache.update({keys[i]: v for i, v in zip(idx, vecs)})
        EMB_CACHE.write_text(json.dumps(cache), encoding="utf-8")
    return [cache[k] for k in keys]


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def load_cases(db):
    from sqlalchemy import select
    from app.db.models import Candidate, CVDocument, ScreeningRun
    from app.schemas.cv import CVSegment

    seen, cases = {}, []  # sha -> case; a CV submitted to two positions has both as correct answers
    for run_id in EVAL_RUNS:
        run = db.get(ScreeningRun, run_id)
        rows = db.execute(select(Candidate, CVDocument).join(CVDocument, CVDocument.candidate_id == Candidate.id)
                          .where(Candidate.run_id == run_id).order_by(Candidate.id)).all()
        for cand, doc in rows:
            if cand.file_sha256 in seen:
                seen[cand.file_sha256]["truth"].add(run.job_id)
                continue
            case = {"candidate_id": cand.id, "truth": {run.job_id},
                    "segments": [CVSegment.model_validate(s) for s in doc.redacted_segments]}
            seen[cand.file_sha256] = case
            cases.append(case)
    return cases


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-llm", action="store_true")
    args = ap.parse_args()

    from app.db.session import SessionLocal
    from app.rag.knowledge import get_embedder
    from app.services import routing
    from app.services.llm import LLMError, get_llm

    db = SessionLocal()
    cases = load_cases(db)
    positions = routing.open_positions(db)
    titles = {p["job_id"]: p["title"] for p in positions}
    emb = get_embedder()
    pvec = embed_cached(emb, [p["profile"][: routing.EMBED_CHARS] for p in positions])
    cvec = embed_cached(emb, ["\n".join(s.text for s in c["segments"])[: routing.EMBED_CHARS] for c in cases])

    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    llm = None if args.no_llm else get_llm()
    stopped = None
    for c, v in zip(cases, cvec):
        ranked = sorted(((routing._cosine(v, pv), p["job_id"]) for p, pv in zip(positions, pvec)), reverse=True)
        order = [j for _, j in ranked]
        c["rank"] = min(order.index(t) for t in c["truth"]) + 1
        c["top1"] = order[0]
        shortlist = [next(p for p in positions if p["job_id"] == j) for j in order[: routing.TOP_K]]
        if llm is None:
            continue
        key = f"v2|{c['candidate_id']}|{','.join(map(str, order[:routing.TOP_K]))}"
        if key not in cache and stopped is None:
            try:
                out = routing.decide(llm, c["segments"], shortlist)
                cache[key] = {k: out[k] for k in ("matches", "summary", "notes")}
                CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
            except LLMError as exc:
                stopped = f"{exc.code}: {exc}"
        got = cache.get(key)
        if got is not None:  # routing v2 may propose up to 2 positions; the first is the agent's main choice
            top = got["matches"][0] if got["matches"] else None
            c["agent"] = {"job_id": top["job_id"] if top else None, "fit": top["fit"] if top else "none",
                          "quotes": [q for m in got["matches"] for q in m["quotes"]],
                          "any_ok": [m["job_id"] for m in got["matches"]]}

    n = len(cases)
    k1 = sum(c["rank"] == 1 for c in cases)
    k3 = sum(c["rank"] <= routing.TOP_K for c in cases)
    done = [c for c in cases if c.get("agent")]
    ka = sum(c["agent"]["job_id"] in c["truth"] for c in done)
    ka_any = sum(bool(set(c["agent"]["any_ok"]) & set(c["truth"])) for c in done)
    multi = sum(len(c["truth"]) > 1 for c in cases)
    fits = Counter(c["agent"]["fit"] for c in done)
    quotes = sum(len(c["agent"]["quotes"]) for c in done)

    def pct(k, m):
        lo, hi = wilson(k, m)
        return f"{k}/{m} ({100 * k / m:.1f}%; KTC 95%: {100 * lo:.1f}–{100 * hi:.1f}%)" if m else "–"

    lines = [
        f"# Đánh giá tác nhân gợi ý vị trí cho CV – {datetime.now():%d/%m/%Y %H:%M}", "",
        f"- Số CV: {n} (CV kiểm định, đã ẩn danh, lấy từ các lượt {EVAL_RUNS}); số vị trí đang mở: {len(positions)}.",
        f"- Đáp án đúng: vị trí mà CV được viết/nộp cho (vị trí của lượt sàng lọc); {multi} CV được nộp cho hai vị trí, chọn vị trí nào trong hai cũng tính đúng.", "",
        "| Chỉ số | Kết quả |", "|---|---|",
        f"| Bước 1 – vị trí giống nhất đúng (top-1, embedding) | {pct(k1, n)} |",
        f"| Bước 1 – vị trí đúng nằm trong {routing.TOP_K} vị trí đầu (top-{routing.TOP_K}) | {pct(k3, n)} |",
        f"| Bước 2 – AI chọn đúng vị trí (lựa chọn đầu tiên) | {pct(ka, len(done))} |",
        f"| Bước 2 – vị trí đúng nằm trong các vị trí AI đề xuất (tối đa {routing.MAX_MATCHES}) | {pct(ka_any, len(done))} |",
        f"| Bước 2 – mức phù hợp AI đánh giá | {dict(fits)} |",
        f"| Bước 2 – số trích dẫn đã kiểm chứng | {quotes} |", "",
    ]
    if stopped:
        lines += [f"**Dừng sớm:** {stopped}. Chạy lại script để tiếp tục ({len(done)}/{n} CV đã có quyết định).", ""]
    lines += ["## Từng CV", "", "| Ứng viên | Vị trí đúng | Hạng (bước 1) | Top-1 bước 1 | AI chọn | Mức phù hợp |", "|---|---|---|---|---|---|"]
    for c in cases:
        a = c.get("agent") or {}
        lines.append(f"| {c['candidate_id']} | {' / '.join(titles[t][:30] for t in sorted(c['truth']))} | {c['rank']} | {titles[c['top1']][:40]} | "
                     f"{titles.get(a.get('job_id'), '–')[:40] if a else '(chưa chạy)'} | {a.get('fit', '')} |")
    out = ROOT / "evals" / "reports" / f"routing_eval_{datetime.now():%Y%m%d}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:14]))
    print("->", out)


if __name__ == "__main__":
    main()
