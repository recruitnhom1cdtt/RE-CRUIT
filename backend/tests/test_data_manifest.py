"""F04: data manifest is consistent with the files on disk and keeps demo/benchmark apart."""

from pathlib import Path

import yaml

DATA = Path(__file__).resolve().parents[2] / "data"


def _manifest() -> dict:
    return yaml.safe_load((DATA / "manifest.yaml").read_text(encoding="utf-8"))


def test_referenced_files_exist_unless_pending():
    m = _manifest()
    for jd in m["jds"].values():
        assert (DATA / jd["file"]).is_file(), jd["file"]
    for cv in m["cvs"]:
        if cv.get("status") == "pending_team":
            continue
        assert (DATA / cv["file"]).is_file(), cv["file"]


def test_every_cv_on_disk_is_in_manifest():
    listed = {cv["file"] for cv in _manifest()["cvs"]}
    on_disk = {p.relative_to(DATA).as_posix() for folder in ("cv_samples", "benchmark/cvs")
               for p in (DATA / folder).rglob("*") if p.is_file() and p.name != ".gitkeep"}
    assert on_disk <= listed, f"unlisted CV files: {on_disk - listed}"


def test_demo_and_benchmark_are_disjoint_by_jd():
    m = _manifest()
    demo_jds = {k for k, v in m["jds"].items() if v["split"] == "demo"}
    bench_jds = {k for k, v in m["jds"].items() if v["split"] == "benchmark"}
    assert demo_jds and bench_jds and not demo_jds & bench_jds
    for cv in m["cvs"]:
        assert cv["split"] == m["jds"][cv["jd"]]["split"]


def test_benchmark_case_ids_unique():
    ids = [cv["case_id"] for cv in _manifest()["cvs"] if cv["split"] == "benchmark"]
    assert len(ids) == len(set(ids)) and len(ids) >= 5
