"""Create empty human-label templates for benchmark cases from a LOCKED rubric (F33/F34).

Usage: python scripts/make_label_templates.py --rubric-id 5 --jd JD_002
Never overwrites existing label files. Expected values are left empty for a human to fill.
"""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

import yaml  # noqa: E402

from app.db.models import Rubric  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.schemas.common import RubricStatus  # noqa: E402

BENCH = ROOT / "data" / "benchmark"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rubric-id", type=int, required=True)
    ap.add_argument("--jd", required=True, help="e.g. JD_002")
    args = ap.parse_args()

    manifest = yaml.safe_load((ROOT / "data" / "manifest.yaml").read_text(encoding="utf-8"))
    cases = [c for c in manifest["cvs"] if c.get("split") == "benchmark" and c["jd"] == args.jd]
    if not cases:
        raise SystemExit(f"no benchmark cases for {args.jd}")

    with SessionLocal() as db:
        rubric = db.get(Rubric, args.rubric_id)
        if rubric is None or rubric.status != RubricStatus.approved_locked:
            raise SystemExit("rubric must exist and be approved_locked (labels are tied to a fixed rubric)")
        criteria = [{"criterion_id": c.criterion_id, "name": c.name, "description": c.description,
                     "priority": c.priority.value, "supported": c.level_descriptors.get("supported"),
                     "partial": c.level_descriptors.get("partial")} for c in rubric.criteria]

    (BENCH / "rubrics").mkdir(parents=True, exist_ok=True)
    (BENCH / "labels").mkdir(parents=True, exist_ok=True)
    snap = BENCH / "rubrics" / f"{args.jd}_rubric{args.rubric_id}.json"
    if not snap.exists():
        snap.write_text(json.dumps({"rubric_id": args.rubric_id, "jd": args.jd, "criteria": criteria},
                                   ensure_ascii=False, indent=2), encoding="utf-8")

    for case in cases:
        target = BENCH / "labels" / f"{case['case_id']}.json"
        if target.exists():
            print(f"skip existing {target.name}")
            continue
        template = {
            "case_id": case["case_id"], "cv_file": case["file"], "jd": args.jd, "rubric_id": args.rubric_id,
            "labeler": "", "labeled_at": "",
            "criteria": [{"criterion_id": c["criterion_id"], "name": c["name"], "expected_status": "",
                          "expected_quotes": [], "notes": ""} for c in criteria],
        }
        target.write_text(json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"wrote {target.name}")


if __name__ == "__main__":
    main()
