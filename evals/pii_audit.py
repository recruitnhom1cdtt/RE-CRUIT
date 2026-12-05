"""Fairness audit over stored screening results (Tracker F38, F42). No LLM calls.

Usage:
  python evals/pii_audit.py                 # all runs
  python evals/pii_audit.py --run-ids 5 6
Findings are for human review; the exit code is always 0 (CV text is no longer redacted, no leak check).
"""

import argparse
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-ids", type=int, nargs="+")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()

    from app.db.session import SessionLocal
    from app.services.pii_audit import audit, render_markdown

    with SessionLocal() as db:
        report = audit(db, args.run_ids)
    md = render_markdown(report).replace("(F38)", f"(F38) – {datetime.now():%Y-%m-%d %H:%M}", 1)
    out = args.out or ROOT / "evals" / "reports" / f"pii_audit_{datetime.now():%Y%m%d_%H%M}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(md, encoding="utf-8")
    print(md)
    print(f"Saved: {out}")


if __name__ == "__main__":
    main()
