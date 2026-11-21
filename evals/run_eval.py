"""Benchmark evaluation (Tracker F33–F35). Compares a screening run against HUMAN labels.

Usage: python evals/run_eval.py --run-id 7
- Cases are matched to candidates by file SHA-256 (data/manifest.yaml -> data files).
- Reports, separately: status agreement per case, Quote Existence, Support Correctness,
  and Python score difference vs. the score implied by human labels.
- With a handful of cases this is a per-case error analysis, not a general accuracy claim.
"""

import argparse
import hashlib
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

STATUSES = ["supported", "partial", "missing", "insufficient_information"]
MIN_N_FOR_METRICS = 50  # below this, agreement is reported as counts with an explicit caveat


@dataclass
class CriterionResult:
    criterion_id: str
    expected: str
    predicted: str
    weight: float
    priority: str
    evidence: list[dict] = field(default_factory=list)  # predicted evidence (quote, quote_exists, support_correct)
    expected_quotes: list[str] = field(default_factory=list)


@dataclass
class CaseResult:
    case_id: str
    candidate_id: str
    criteria: list[CriterionResult]
    predicted_score: float | None


def _norm(s: str) -> str:
    from app.services.normalization import normalize_for_match
    return normalize_for_match(s)


def _score_from(statuses: dict[str, str], crits: list[CriterionResult]) -> float:
    contrib = {"supported": 1.0, "partial": 0.5}
    return round(sum(contrib.get(statuses[c.criterion_id], 0.0) * c.weight for c in crits), 2)


def evaluate(cases: list[CaseResult]) -> dict:
    confusion: Counter = Counter()
    per_case = []
    quotes_total = quotes_exist = 0
    accepted_total = accepted_human_ok = accepted_overlap = 0
    score_diffs = []
    for case in cases:
        agree = sum(1 for c in case.criteria if c.expected == c.predicted)
        diffs = []
        for c in case.criteria:
            confusion[(c.expected, c.predicted)] += 1
            if c.expected != c.predicted:
                diffs.append({"criterion_id": c.criterion_id, "expected": c.expected, "predicted": c.predicted})
            for e in c.evidence:
                quotes_total += 1
                quotes_exist += bool(e.get("quote_exists"))
                if e.get("quote_exists") and e.get("support_correct") and c.predicted in ("supported", "partial"):
                    accepted_total += 1
                    accepted_human_ok += c.expected in ("supported", "partial")
                    q = _norm(e["quote"])
                    accepted_overlap += any(q in _norm(x) or _norm(x) in q for x in c.expected_quotes if x)
        expected_score = _score_from({c.criterion_id: c.expected for c in case.criteria}, case.criteria)
        if case.predicted_score is not None:
            score_diffs.append(abs(case.predicted_score - expected_score))
        per_case.append({
            "case_id": case.case_id, "candidate_id": case.candidate_id, "criteria": len(case.criteria),
            "agreement": agree, "expected_score": expected_score, "predicted_score": case.predicted_score,
            "disagreements": diffs,
        })
    n = sum(confusion.values())
    return {
        "n_cases": len(cases),
        "n_criteria": n,
        "status_agreement": {"agree": sum(v for (e, p), v in confusion.items() if e == p), "total": n},
        "confusion": {f"{e}->{p}": v for (e, p), v in sorted(confusion.items())},
        "quote_existence": {"exist": quotes_exist, "total": quotes_total},
        "support_correctness": {
            "accepted_evidence": accepted_total,
            "human_label_agrees_criterion_met": accepted_human_ok,
            "overlaps_human_quote": accepted_overlap,
        },
        "score_abs_diff": {"mean": round(sum(score_diffs) / len(score_diffs), 2) if score_diffs else None,
                           "max": round(max(score_diffs), 2) if score_diffs else None},
        "per_case": per_case,
        "small_sample_warning": n < MIN_N_FOR_METRICS,
    }


def _pct(a: int, b: int) -> str:
    return f"{a}/{b} ({a / b * 100:.0f}%)" if b else "0/0"


def render_markdown(report: dict, meta: dict) -> str:
    sa, qe, sc = report["status_agreement"], report["quote_existence"], report["support_correctness"]
    lines = [
        f"# Báo cáo eval – lượt #{meta['run_id']}",
        "",
        f"- Thời điểm: {meta['generated_at']} · Model: {meta.get('model')} · Prompt: {meta.get('prompts')} · Rubric: #{meta.get('rubric_id')}",
        f"- Số ca: {report['n_cases']} · Số cặp ca–tiêu chí: {report['n_criteria']}",
    ]
    if report["small_sample_warning"]:
        lines.append("- ⚠️ **Mẫu nhỏ**: các con số dưới đây là đếm thô để phân tích lỗi, KHÔNG phải độ chính xác tổng quát.")
    prov = meta.get("label_provenance") or {}
    pre = {k: v for k, v in prov.items() if v["source"] != "human"}
    if pre:
        n_crit = sum((v["changes"] or {}).get("criteria", 0) for v in pre.values())
        n_st = sum((v["changes"] or {}).get("status_changed", 0) for v in pre.values())
        lines.append(f"- ⚠️ **Nguồn nhãn**: {len(pre)}/{len(prov)} ca có nhãn do một mô hình AI khác gợi ý trước, người duyệt sửa lại "
                     f"(quyết định của nhóm 16/11/2026). Người duyệt đã đổi {_pct(n_st, n_crit)} trạng thái so với gợi ý. "
                     "Người duyệt dễ đồng ý với gợi ý có sẵn, nên mức đồng thuận có thể cao hơn so với nhãn người gán độc lập.")
    lines += [
        "",
        "## Tổng hợp",
        f"- Đồng thuận trạng thái với nhãn người: {_pct(sa['agree'], sa['total'])}",
        f"- Quote Existence (trích dẫn tồn tại trong CV): {_pct(qe['exist'], qe['total'])}",
        f"- Support Correctness – bằng chứng hệ thống chấp nhận mà người gán cũng coi tiêu chí là đạt: "
        f"{_pct(sc['human_label_agrees_criterion_met'], sc['accepted_evidence'])}; trùng với trích dẫn người gán: "
        f"{_pct(sc['overlaps_human_quote'], sc['accepted_evidence'])}",
        f"- Chênh lệch điểm so với điểm suy từ nhãn người: trung bình {report['score_abs_diff']['mean']}, lớn nhất {report['score_abs_diff']['max']}",
        "",
        "## Ma trận nhầm lẫn (nhãn người → hệ thống)",
        *[f"- `{k}`: {v}" for k, v in report["confusion"].items()],
        "",
        "## Phân tích từng ca",
    ]
    for c in report["per_case"]:
        lines.append(f"### {c['case_id']} ({c['candidate_id']}) – đồng thuận {c['agreement']}/{c['criteria']}, "
                     f"điểm hệ thống {c['predicted_score']} vs nhãn {c['expected_score']}")
        lines += [f"- {d['criterion_id']}: người `{d['expected']}` · hệ thống `{d['predicted']}`" for d in c["disagreements"]] or ["- Không có bất đồng."]
    lines += ["", "## Giới hạn", f"- Benchmark nhỏ ({report['n_cases']} ca). Không dùng benchmark để chỉnh prompt."]
    if pre:
        lines.append("- Nhãn không hoàn toàn độc lập: một mô hình AI khác (không phải Gemini) gợi ý trước, người duyệt sửa. Mô hình sàng lọc là Gemini, "
                     "khác với mô hình gợi ý nhãn.")
    return "\n".join(lines) + "\n"


def load_cases_from_run(run_id: int) -> tuple[list[CaseResult], dict]:
    import yaml
    from sqlalchemy import select

    from app.db.models import Candidate, CandidateScoreRecord, CriterionAssessmentRecord, Rubric, ScreeningRun
    from app.db.session import SessionLocal

    manifest = yaml.safe_load((ROOT / "data" / "manifest.yaml").read_text(encoding="utf-8"))
    by_hash = {}
    for cv in manifest["cvs"]:
        if cv.get("split") == "benchmark":
            by_hash[hashlib.sha256((ROOT / "data" / cv["file"]).read_bytes()).hexdigest()] = cv["case_id"]

    cases, provenance = [], {}
    with SessionLocal() as db:
        run = db.get(ScreeningRun, run_id)
        if run is None:
            raise SystemExit(f"run {run_id} not found")
        rubric = db.get(Rubric, run.rubric_id)
        crit = {c.criterion_id: c for c in rubric.criteria}
        for cand in db.execute(select(Candidate).where(Candidate.run_id == run_id)).scalars():
            case_id = by_hash.get(cand.file_sha256)
            label_file = ROOT / "data" / "benchmark" / "labels" / f"{case_id}.json"
            if not case_id or not label_file.exists():
                continue
            labels = json.loads(label_file.read_text(encoding="utf-8"))
            if labels.get("rubric_id") != run.rubric_id:
                raise SystemExit(f"{case_id}: labels were made on rubric {labels.get('rubric_id')}, run uses {run.rubric_id}")
            if any(c["expected_status"] not in STATUSES for c in labels["criteria"]):
                raise SystemExit(f"{case_id}: labels incomplete")
            provenance[case_id] = {"source": labels.get("label_source", "human"),
                                   "changes": labels.get("prelabel_changes")}
            recs = {r.criterion_id: r for r in db.execute(select(CriterionAssessmentRecord).where(
                CriterionAssessmentRecord.run_id == run_id, CriterionAssessmentRecord.candidate_id == cand.id)).scalars()}
            if not recs:
                continue
            score = db.get(CandidateScoreRecord, (run_id, cand.id))
            cases.append(CaseResult(case_id, cand.id, [
                CriterionResult(
                    l["criterion_id"], l["expected_status"], recs[l["criterion_id"]].status.value,
                    crit[l["criterion_id"]].weight_normalized, crit[l["criterion_id"]].priority.value,
                    [{"quote": e.quote, "quote_exists": e.quote_exists, "support_correct": e.support_correct}
                     for e in recs[l["criterion_id"]].evidence],
                    l.get("expected_quotes", []),
                ) for l in labels["criteria"]
            ], score.total_score if score else None))
        meta = {"run_id": run_id, "rubric_id": run.rubric_id, "model": run.model_name, "prompts": run.prompt_versions,
                "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "label_provenance": {c.case_id: provenance[c.case_id] for c in cases}}
    return sorted(cases, key=lambda c: c.case_id), meta


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-id", type=int, required=True)
    args = ap.parse_args()
    cases, meta = load_cases_from_run(args.run_id)
    if not cases:
        raise SystemExit("no labelled benchmark cases found in this run")
    report = evaluate(cases)
    out = ROOT / "evals" / "reports"
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{datetime.now():%Y%m%d-%H%M}_run{args.run_id}"
    (out / f"{stem}.json").write_text(json.dumps({"meta": meta, **report}, ensure_ascii=False, indent=2), encoding="utf-8")
    (out / f"{stem}.md").write_text(render_markdown(report, meta), encoding="utf-8")
    print(f"wrote evals/reports/{stem}.md")


if __name__ == "__main__":
    main()
