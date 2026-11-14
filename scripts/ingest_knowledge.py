"""Load the three knowledge sources into PostgreSQL/pgvector (Tracker F22).

Usage: python scripts/ingest_knowledge.py            # only files with status "approved"
       python scripts/ingest_knowledge.py --allow-draft   # explicit override for local testing
Uses one embedding API call per ~100 items.
"""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.db.session import SessionLocal  # noqa: E402
from app.rag.knowledge import get_embedder, ingest_file  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--allow-draft", action="store_true")
    args = ap.parse_args()
    files = sorted((ROOT / "data" / "knowledge_base").glob("*.json"))
    with SessionLocal() as db:
        for f in files:
            try:
                n = ingest_file(db, f, get_embedder(), allow_draft=args.allow_draft)
                print(f"{f.name}: {n} items ingested")
            except PermissionError as exc:
                print(f"SKIPPED {exc}")


if __name__ == "__main__":
    main()
