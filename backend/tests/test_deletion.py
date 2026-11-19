"""Deleting a CV or a whole position (HR only, audited) without loosening the locked-rubric invariant."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from tests.conftest import DATA
from tests.test_decisions_and_retry import _run
from tests.test_runs_api import HM, HR, env  # noqa: F401  (fixture re-export)

CV1 = DATA / "cv_samples" / "JD_001" / "CV_001.pdf"
CV2 = DATA / "cv_samples" / "JD_001" / "CV_002.pdf"


def test_delete_one_cv_keeps_the_others(env):  # noqa: F811
    client, _, engine = env
    run_id, _ = _run(client, CV1, CV2)
    cids = [c["candidate_id"] for c in client.get(f"/api/runs/{run_id}", headers=HR).json()["candidates"]]
    url = f"/api/runs/{run_id}/candidates/{cids[0]}"
    assert client.delete(url, headers=HM).status_code == 403
    assert client.delete(url, headers=HR).status_code == 200
    left = [c["candidate_id"] for c in client.get(f"/api/runs/{run_id}", headers=HR).json()["candidates"]]
    assert left == cids[1:]
    with engine.connect() as c:
        for table in ("candidate_identities", "cv_documents", "criterion_assessments", "evidence", "candidate_scores"):
            assert c.execute(text(f"SELECT count(*) FROM {table} WHERE candidate_id=:c"), {"c": cids[0]}).scalar() == 0
        assert c.execute(text("SELECT count(*) FROM audit_events WHERE action='candidate_deleted' AND entity_id=:c"),
                         {"c": cids[0]}).scalar() == 1
    assert client.delete(url, headers=HR).status_code == 404


def test_delete_position_removes_locked_rubric_runs_and_cvs(env):  # noqa: F811
    client, _, engine = env
    run_id, rid = _run(client, CV1)
    job_id = client.get(f"/api/runs/{run_id}", headers=HR).json()["job_id"]
    assert client.delete(f"/api/jobs/{job_id}", headers=HM).status_code == 403
    r = client.delete(f"/api/jobs/{job_id}", headers=HR)
    assert r.status_code == 200 and r.json()["runs"] == 1 and r.json()["cvs"] == 1
    assert client.get(f"/api/jobs/{job_id}", headers=HR).status_code == 404
    assert client.get(f"/api/rubrics/{rid}", headers=HR).status_code == 404
    with engine.connect() as c:
        assert c.execute(text("SELECT count(*) FROM screening_runs WHERE id=:r"), {"r": run_id}).scalar() == 0
        assert c.execute(text("SELECT count(*) FROM audit_events WHERE action LIKE 'job_deleted:%' AND entity_id=:j"),
                         {"j": str(job_id)}).scalar() == 1


def test_locked_rubric_still_immutable_outside_purge(env):  # noqa: F811
    client, _, engine = env
    _, rid = _run(client, CV1)
    with pytest.raises(DBAPIError):
        with engine.begin() as c:
            c.execute(text("UPDATE rubrics SET version = version WHERE id=:r"), {"r": rid})
    with pytest.raises(DBAPIError):
        with engine.begin() as c:
            c.execute(text("DELETE FROM rubric_criteria WHERE rubric_id=:r"), {"r": rid})
    # Even with the purge flag, UPDATE of a locked rubric is refused.
    with pytest.raises(DBAPIError):
        with engine.begin() as c:
            c.execute(text("SET LOCAL recruit.purge = 'on'"))
            c.execute(text("UPDATE rubrics SET version = version WHERE id=:r"), {"r": rid})
