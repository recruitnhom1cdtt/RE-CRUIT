"""Run one screening (Agents 2-4) from the command line, without the UI.

The run is stored like a UI run, so results show up at http://localhost:3000/runs/<id>.

  python scripts/run_screening.py --rubric-id 1 --cv data/cv_samples/JD_001/CV_001.pdf data/cv_samples/JD_001/CV_002.pdf
  python scripts/run_screening.py --rubric-id 1 --no-structure --cv ...   # saves 1 Gemini call per CV

Gemini calls: roughly 2-6 per parsed CV (judge + verifier + up to 2 re-asks) + 1 for the copilot.
"""

import argparse
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rubric-id", type=int, required=True)
    ap.add_argument("--cv", type=Path, nargs="+", required=True)
    ap.add_argument("--no-structure", action="store_true", help="skip the Agent 2 structured view (not used for scoring)")
    args = ap.parse_args()
    if args.no_structure:
        os.environ["STRUCTURE_CV_ENABLED"] = "false"  # must be set before settings are first read

    from sqlalchemy import select

    from app.core.checkpoint import ensure_checkpoint_tables
    from app.db.models import Candidate, CandidateScoreRecord, ScreeningRun
    from app.db.session import SessionLocal
    from app.services import runs as run_service

    ensure_checkpoint_tables()
    files = [(p.name, p.read_bytes()) for p in args.cv]
    with SessionLocal() as db:
        run, cv_inputs = run_service.create_run(db, args.rubric_id, files)
        run_id = run.id
    print(f"run {run_id}: {len(files)} CV, rubric {args.rubric_id}", flush=True)
    t0 = time.monotonic()
    run_service.execute_run(run_id, cv_inputs)
    with SessionLocal() as db:
        r = db.get(ScreeningRun, run_id)
        print(f"status={r.status.value} in {time.monotonic() - t0:.0f}s"
              + (f" | {r.error_message}" if r.error_message else ""))
        print(f"langfuse_trace_id={r.langfuse_trace_id}")
        for c in db.execute(select(Candidate).where(Candidate.run_id == run_id).order_by(Candidate.id)).scalars():
            s = db.get(CandidateScoreRecord, (run_id, c.id))
            print(f"  {c.id}: parse={c.parse_status.value} score={s.total_score if s else '-'}"
                  + (f" must_have_flags={len(s.must_have_flags)}" if s else "")
                  + (f" error={c.screening_error}" if c.screening_error else ""))
    print(f"UI: http://localhost:3000/runs/{run_id}")


if __name__ == "__main__":
    main()
