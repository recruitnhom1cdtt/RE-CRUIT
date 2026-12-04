"""Fixes from the hosted-trial feedback (19/11/2026): CV uploaded as JD, archiving JDs, consistent rounding."""

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from app.api.jobs import looks_like_cv
from app.db.session import get_db
from app.main import app
from app.schemas.common import Priority, RequirementStatus as S
from app.services.comparison import CandidateResultInfo, CriterionInfo, build_comparison
from app.services.documents import parse_document, segments_to_text
from tests.conftest import DATA


def _text(p: Path) -> str:
    return segments_to_text(parse_document(p.name, p.read_bytes()).segments)


JD_FILES = sorted((DATA / "jd_samples").glob("*.docx")) + sorted((DATA / "benchmark" / "jds").glob("*.*"))
CV_FILES = sorted((DATA / "cv_samples").rglob("*.pdf")) + sorted((DATA / "benchmark" / "cvs").rglob("B*.*"))


@pytest.mark.parametrize("path", JD_FILES, ids=lambda p: p.name)
def test_real_jds_are_not_flagged_as_cv(path):
    assert looks_like_cv(_text(path)) is False


@pytest.mark.parametrize("path", CV_FILES, ids=lambda p: p.name)
def test_real_cvs_are_flagged(path):
    assert looks_like_cv(_text(path)) is True


@pytest.fixture
def client(test_engine):
    Session = sessionmaker(bind=test_engine, expire_on_commit=False)

    def _db():
        with Session() as db:
            yield db

    app.dependency_overrides[get_db] = _db
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def test_cv_upload_blocked_unless_forced_and_jd_can_be_archived(client):
    hr = {"X-Role": "hr"}
    cv = DATA / "cv_samples" / "JD_001" / "CV_001.pdf"
    r = client.post("/api/jobs", headers=hr, files={"file": (cv.name, cv.read_bytes())})
    assert r.status_code == 400 and r.json()["error"]["code"] == "looks_like_cv"
    r = client.post("/api/jobs", headers=hr, files={"file": (cv.name, cv.read_bytes())}, data={"force": "true"})
    assert r.status_code == 200
    job_id = r.json()["id"]
    assert client.post(f"/api/jobs/{job_id}/archive", headers={"X-Role": "hiring_manager"}, json={"archived": True}).status_code == 403
    assert client.post(f"/api/jobs/{job_id}/archive", headers=hr, json={"archived": True}).json()["archived"] is True
    assert job_id not in [j["id"] for j in client.get("/api/jobs", headers=hr).json()]
    assert job_id in [j["id"] for j in client.get("/api/jobs?include_archived=true", headers=hr).json()]


def test_position_stats_and_candidates_endpoint(client):
    hr = {"X-Role": "hr"}
    jd = DATA / "jd_samples" / "JD_002.docx"
    job = client.post("/api/jobs", headers=hr, files={"file": (jd.name, jd.read_bytes())}).json()
    assert job["status"] == "draft" and job["counts"]["matches"] == 0 and job["jd_version"] == 1
    assert client.get(f"/api/jobs/{job['id']}/matches", headers={"X-Role": "hiring_manager"}).json() == []
    assert client.get("/api/jobs/999999/matches", headers=hr).status_code == 404


def test_explanation_rounds_half_up_like_the_ui():
    crit = [CriterionInfo("C01", "A", Priority.must_have, 100, "G")]
    row = build_comparison([CandidateResultInfo("CAND-001", 11.25, {"G": 11.25}, [], {"C01": S.partial})], crit)[0]
    assert row.explanation.startswith("Điểm 11.3/100")
