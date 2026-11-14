"""F21 DB tests against the real PostgreSQL test database (recruit_test).

Runs Alembic downgrade->upgrade so migrations themselves are exercised. Skipped if the test
database is unreachable.
"""

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.exc import DBAPIError, OperationalError

from app.core.config import get_settings

BACKEND = Path(__file__).resolve().parents[1]
URL = get_settings().test_database_url


@pytest.fixture(scope="module")
def engine():
    eng = create_engine(URL)
    try:
        eng.connect().close()
    except OperationalError:
        pytest.skip("test database not reachable")
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "migrations"))
    cfg.set_main_option("sqlalchemy.url", URL.replace("%", "%%"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield eng
    eng.dispose()


def _make_rubric(conn, status: str) -> int:
    job_id = conn.execute(text("INSERT INTO jobs(title, raw_text) VALUES ('BA Intern', 'jd') RETURNING id")).scalar()
    rid = conn.execute(
        text(
            "INSERT INTO rubrics(job_id, version, status, competency_groups) "
            "VALUES (:j, 1, 'draft', '[\"G1\",\"G2\",\"G3\",\"G4\"]') RETURNING id"
        ),
        {"j": job_id},
    ).scalar()
    conn.execute(
        text(
            "INSERT INTO rubric_criteria(rubric_id, criterion_id, name, description, priority, weight_raw, "
            "competency_group, level_descriptors, accepted_evidence_types, order_index) "
            "VALUES (:r, 'C01', 'SQL', 'd', 'must_have', 10, 'G1', '{}', '[]', 0)"
        ),
        {"r": rid},
    )
    if status != "draft":
        conn.execute(text("UPDATE rubrics SET status = 'hr_reviewed' WHERE id = :r"), {"r": rid})
    if status == "approved_locked":
        conn.execute(text("UPDATE rubrics SET status = 'approved_locked' WHERE id = :r"), {"r": rid})
    return rid


def test_pgvector_enabled(engine):
    with engine.connect() as conn:
        assert conn.execute(text("SELECT extversion FROM pg_extension WHERE extname='vector'")).scalar()


def test_locked_rubric_and_criteria_are_immutable(engine):
    with engine.begin() as conn:
        rid = _make_rubric(conn, "approved_locked")
    for stmt in (
        "UPDATE rubrics SET rationale = 'x' WHERE id = :r",
        "UPDATE rubrics SET status = 'draft' WHERE id = :r",
        "UPDATE rubric_criteria SET weight_raw = 99 WHERE rubric_id = :r",
        "DELETE FROM rubric_criteria WHERE rubric_id = :r",
    ):
        with pytest.raises(DBAPIError, match="locked"):
            with engine.begin() as conn:
                conn.execute(text(stmt), {"r": rid})


def test_draft_rubric_is_editable(engine):
    with engine.begin() as conn:
        rid = _make_rubric(conn, "draft")
        conn.execute(text("UPDATE rubric_criteria SET weight_raw = 20 WHERE rubric_id = :r"), {"r": rid})


def test_screening_run_requires_locked_rubric(engine):
    with engine.begin() as conn:
        draft = _make_rubric(conn, "hr_reviewed")
        locked = _make_rubric(conn, "approved_locked")
    with pytest.raises(DBAPIError, match="approved_locked"):
        with engine.begin() as conn:
            conn.execute(text("INSERT INTO screening_runs(job_id, rubric_id, status, prompt_versions) "
                              "SELECT job_id, id, 'pending', '{}' FROM rubrics WHERE id = :r"), {"r": draft})
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO screening_runs(job_id, rubric_id, status, prompt_versions) "
                          "SELECT job_id, id, 'pending', '{}' FROM rubrics WHERE id = :r"), {"r": locked})


def test_candidate_id_sequence_and_format(engine):
    with engine.connect() as conn:
        a = conn.execute(text("SELECT next_candidate_id()")).scalar()
        b = conn.execute(text("SELECT next_candidate_id()")).scalar()
    assert a.startswith("CAND-") and len(a) >= 8 and a != b


def test_candidates_table_has_no_pii_columns(engine):
    pii = {"full_name", "email", "phone", "address", "date_of_birth", "gender", "hometown",
           "marital_status", "national_id", "social_links"}
    with engine.connect() as conn:
        for table in ("candidates", "cv_documents", "criterion_assessments", "evidence", "candidate_scores",
                      "interview_questions"):
            cols = set(conn.execute(text(
                "SELECT column_name FROM information_schema.columns WHERE table_name = :t"), {"t": table}).scalars())
            assert not cols & pii, f"{table} must not hold PII columns: {cols & pii}"
