"""Position analytics: one rubric version, deduplicated CVs, coverage per criterion and summary."""

from tests.conftest import DATA
from tests.test_decisions_and_retry import _run
from tests.test_runs_api import HR, HM, env  # noqa: F401  (fixture re-export)

CV1 = DATA / "cv_samples" / "JD_001" / "CV_001.pdf"
CV2 = DATA / "cv_samples" / "JD_001" / "CV_002.pdf"


def test_job_analytics_counts_and_coverage(env):  # noqa: F811
    client, _, _ = env
    run_id, rid = _run(client, CV1, CV2)
    job_id = client.get(f"/api/runs/{run_id}", headers=HR).json()["job_id"]
    d = client.get(f"/api/jobs/{job_id}/analytics", headers=HM).json()
    assert d["rubric_id"] == rid and d["summary"]["count"] == 2
    assert len(d["candidates"]) == 2 and all(c["group_scores"] for c in d["candidates"])
    n_crit = len(d["criteria"])
    assert len(d["coverage"]) == n_crit
    for row in d["coverage"]:
        assert sum(row["counts"].values()) == 2  # every candidate has exactly one status per criterion
        assert set(row["counts"]) == {"supported", "partial", "missing", "insufficient_information"}
    s = d["summary"]
    assert s["min"] <= s["median"] <= s["max"] and s["decisions"] == {"none": 2}


def test_job_analytics_empty_position(env):  # noqa: F811
    client, _, _ = env
    from tests.test_runs_api import _rubric
    rid = _rubric(client, lock=False)
    job_id = client.get(f"/api/rubrics/{rid}", headers=HR).json()["job_id"]
    d = client.get(f"/api/jobs/{job_id}/analytics", headers=HR).json()
    assert d["candidates"] == [] and d["summary"] is None
    assert client.get("/api/jobs/999999/analytics", headers=HR).status_code == 404
