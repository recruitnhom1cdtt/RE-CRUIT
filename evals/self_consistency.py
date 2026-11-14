"""Self-consistency of Agent 3 (Tracker F36, P1).

Runs the SAME CVs against the SAME locked rubric several times and measures how stable the LLM's
status assignment is. Scoring itself is deterministic Python; any score spread comes only from
status changes. This measures stability, NOT accuracy (accuracy needs human labels: run_eval.py).

Two modes:
  # compare runs that already exist (e.g. made via the UI), same rubric, same CV files
  python evals/self_consistency.py --run-ids 5 6 7

  # create and execute N runs now (costs Gemini quota: about (2-3 calls x CVs + 1) per run)
  python evals/self_consistency.py --execute --rubric-id 1 --repeats 3 --cv data/cv_samples/JD_001/CV_001.pdf ...

Candidates are matched across runs by file SHA-256 (each run gives new CAND ids).
"""

import argparse
import statistics
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

# One run = {file_sha256: {"label": str, "statuses": {criterion_id: status}, "score": float | None}}
Run = dict[str, dict]


def consistency(runs: list[Run]) -> dict:
    """Pure metric function (unit-tested). Only CVs scored in every run are compared."""
    if len(runs) < 2:
        raise ValueError("need at least 2 runs")
    shared = set.intersection(*[{h for h, c in r.items() if c.get("score") is not None} for r in runs])
    per_cv = []
    total_crit = unanimous_crit = 0
    modal_sum = 0.0
    flip_pairs: Counter = Counter()
    for h in sorted(shared, key=lambda x: runs[0][x]["label"]):
        crit_ids = sorted(set.intersection(*[set(r[h]["statuses"]) for r in runs]))
        flips = []
        cv_unanimous = 0
        for cid in crit_ids:
            seq = [r[h]["statuses"][cid] for r in runs]
            counts = Counter(seq)
            modal = counts.most_common(1)[0][1] / len(seq)
            modal_sum += modal
            total_crit += 1
            if len(counts) == 1:
                unanimous_crit += 1
                cv_unanimous += 1
            else:
                flips.append({"criterion_id": cid, "statuses": seq})
                flip_pairs[tuple(sorted(counts))] += 1
        scores = [float(r[h]["score"]) for r in runs]
        per_cv.append({
            "label": runs[0][h]["label"],
            "criteria": len(crit_ids),
            "unanimous": cv_unanimous,
            "scores": scores,
            "score_range": round(max(scores) - min(scores), 2),
            "score_stdev": round(statistics.pstdev(scores), 2),
            "flips": flips,
        })
    return {
        "runs": len(runs),
        "cvs_compared": len(per_cv),
        "cvs_skipped": len(set().union(*[set(r) for r in runs]) - shared),
        "criteria_compared": total_crit,
        "unanimous_rate": round(unanimous_crit / total_crit, 3) if total_crit else None,
        "mean_modal_agreement": round(modal_sum / total_crit, 3) if total_crit else None,
        "max_score_range": max((c["score_range"] for c in per_cv), default=None),
        "flip_types": {" ↔ ".join(k): v for k, v in flip_pairs.most_common()},
        "per_cv": per_cv,
    }


def render_markdown(result: dict, run_ids: list[int], rubric_id: int, models: set) -> str:
    lines = [
        f"# Self-consistency – rubric {rubric_id}, runs {', '.join(map(str, run_ids))}",
        "",
        f"_Tạo lúc {datetime.now():%Y-%m-%d %H:%M}. Model: {', '.join(sorted(m for m in models if m)) or '?'}._",
        "",
        "> Đo **độ ổn định** khi chạy lặp lại cùng CV + cùng rubric đã khóa. Không phải độ chính xác "
        "(độ chính xác cần nhãn của người: `evals/run_eval.py`). Điểm do Python tính nên chênh lệch điểm "
        "chỉ đến từ việc LLM đổi trạng thái tiêu chí. Mẫu nhỏ → đọc như phân tích từng ca.",
        "",
        "| Chỉ số | Giá trị |",
        "|---|---|",
        f"| Số lượt chạy | {result['runs']} |",
        f"| CV so sánh được (có điểm ở mọi lượt) | {result['cvs_compared']} (bỏ qua {result['cvs_skipped']}) |",
        f"| Số cặp (CV × tiêu chí) | {result['criteria_compared']} |",
        f"| Tỷ lệ tiêu chí giữ nguyên trạng thái ở mọi lượt | {_pct(result['unanimous_rate'])} |",
        f"| Đồng thuận trung bình với trạng thái đa số | {_pct(result['mean_modal_agreement'])} |",
        f"| Chênh lệch điểm lớn nhất của một CV | {'–' if result['max_score_range'] is None else result['max_score_range']} |",
        "",
    ]
    if result["flip_types"]:
        lines += ["## Kiểu dao động trạng thái", "", "| Cặp trạng thái | Số lần |", "|---|---|"]
        lines += [f"| {k} | {v} |" for k, v in result["flip_types"].items()] + [""]
    lines += ["## Theo từng CV", "", "| CV | Tiêu chí ổn định | Điểm các lượt | Chênh lệch |", "|---|---|---|---|"]
    for c in result["per_cv"]:
        lines.append(f"| {c['label']} | {c['unanimous']}/{c['criteria']} | "
                     f"{' / '.join(f'{s:g}' for s in c['scores'])} | {c['score_range']} |")
    for c in result["per_cv"]:
        if c["flips"]:
            lines += ["", f"**{c['label']}** – tiêu chí dao động:"]
            lines += [f"- {f['criterion_id']}: {' → '.join(f['statuses'])}" for f in c["flips"]]
    return "\n".join(lines) + "\n"


def _pct(x):
    return "–" if x is None else f"{x * 100:.1f}%"


def _manifest_labels() -> dict[str, str]:
    """sha256 -> "JD_001/CV_002" or "B03" for files listed in data/manifest.yaml."""
    import hashlib

    import yaml

    manifest = yaml.safe_load((ROOT / "data" / "manifest.yaml").read_text(encoding="utf-8"))
    out = {}
    for cv in manifest.get("cvs", []):
        f = ROOT / "data" / cv["file"]
        if f.exists():
            out[hashlib.sha256(f.read_bytes()).hexdigest()] = cv.get("case_id") or f"{cv['jd']}/{Path(cv['file']).stem}"
    return out


def load_runs(run_ids: list[int]) -> tuple[list[Run], int, set]:
    from sqlalchemy import select

    from app.db.models import Candidate, CandidateScoreRecord, CriterionAssessmentRecord, ScreeningRun
    from app.db.session import SessionLocal

    labels = _manifest_labels()
    runs, rubric_ids, models = [], set(), set()
    with SessionLocal() as db:
        for rid in run_ids:
            run = db.get(ScreeningRun, rid)
            if run is None:
                raise SystemExit(f"run {rid} not found")
            rubric_ids.add(run.rubric_id)
            models.add(run.model_name)
            data: Run = {}
            for cand in db.execute(select(Candidate).where(Candidate.run_id == rid)).scalars():
                recs = db.execute(select(CriterionAssessmentRecord).where(
                    CriterionAssessmentRecord.run_id == rid, CriterionAssessmentRecord.candidate_id == cand.id)).scalars()
                score = db.get(CandidateScoreRecord, (rid, cand.id))
                data[cand.file_sha256] = {
                    # Never the uploaded filename (it lives in the HR-only PII table and may hold a name).
                    "label": labels.get(cand.file_sha256) or f"{cand.id} (sha {cand.file_sha256[:8]})",
                    "statuses": {r.criterion_id: r.status.value for r in recs},
                    "score": float(score.total_score) if score else None,
                }
            runs.append(data)
    if len(rubric_ids) != 1:
        raise SystemExit(f"runs use different rubrics {sorted(rubric_ids)}; self-consistency needs one locked rubric")
    return runs, rubric_ids.pop(), models


def execute_runs(rubric_id: int, cv_paths: list[Path], repeats: int) -> list[int]:
    from app.db.models import ScreeningRun
    from app.db.session import SessionLocal
    from app.services import runs as run_service

    files = [(p.name, p.read_bytes()) for p in cv_paths]
    ids = []
    for i in range(repeats):
        with SessionLocal() as db:
            run, cv_inputs = run_service.create_run(db, rubric_id, files)
            run_id = run.id
        print(f"[{i + 1}/{repeats}] run {run_id}: screening {len(files)} CV…", flush=True)
        run_service.execute_run(run_id, cv_inputs)
        with SessionLocal() as db:
            r = db.get(ScreeningRun, run_id)
            print(f"    -> {r.status.value}{' | ' + r.error_message if r.error_message else ''}", flush=True)
        ids.append(run_id)
    return ids


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--run-ids", type=int, nargs="+")
    ap.add_argument("--execute", action="store_true")
    ap.add_argument("--rubric-id", type=int)
    ap.add_argument("--cv", type=Path, nargs="+")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()

    if args.execute:
        if not (args.rubric_id and args.cv) or not 2 <= args.repeats <= 5:
            raise SystemExit("--execute needs --rubric-id, --cv and --repeats between 2 and 5")
        est = args.repeats * (3 * len(args.cv) + 1)
        print(f"Ước tính tối đa ~{est} lượt gọi Gemini (free tier: 20 lượt/ngày/model).", flush=True)
        run_ids = execute_runs(args.rubric_id, args.cv, args.repeats)
    elif args.run_ids and len(args.run_ids) >= 2:
        run_ids = args.run_ids
    else:
        raise SystemExit("give --run-ids (>=2) or --execute")

    runs, rubric_id, models = load_runs(run_ids)
    result = consistency(runs)
    md = render_markdown(result, run_ids, rubric_id, models)
    out = args.out or ROOT / "evals" / "reports" / f"self_consistency_runs_{'_'.join(map(str, run_ids))}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")
    print(md)
    print(f"Saved: {out}")


if __name__ == "__main__":
    main()
