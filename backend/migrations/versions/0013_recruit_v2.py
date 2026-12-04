"""RE:CRUIT 2.0: job lifecycle + JD versions, Candidate Pool (candidates, CV documents/versions, profile
versions, data-processing permissions, identity matches), candidate-job matches, HR feedback, contacts,
workflow events and agent runs. Existing screenings are moved into the pool (permission: pending).

Revision ID: 0013
Revises: 0012
"""
import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision: str = "0013"
down_revision: Union[str, None] = "0012"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

TS = lambda name="created_at": sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)  # noqa: E731


def _schema() -> None:
    op.add_column("jobs", sa.Column("status", sa.String(20), nullable=False, server_default="draft"))
    op.add_column("jobs", sa.Column("opened_at", sa.DateTime(timezone=True)))
    op.add_column("jobs", sa.Column("conversation", JSONB(), nullable=False, server_default="[]"))
    op.add_column("jobs", sa.Column("review_comment", sa.Text()))
    op.create_table(
        "job_descriptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("note", sa.Text()),
        sa.Column("created_by", sa.String(50), nullable=False),
        TS(),
        sa.UniqueConstraint("job_id", "version", name="uq_jd_job_version"),
    )
    op.add_column("rubrics", sa.Column("jd_version_id", sa.Integer(),
                                       sa.ForeignKey("job_descriptions.id", ondelete="SET NULL")))
    op.create_table(
        "pool_candidates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="incomplete"),
        sa.Column("profile", JSONB()),
        sa.Column("embedding", JSONB()),
        TS(), TS("updated_at"),
    )
    op.create_table(
        "pool_identities",
        sa.Column("pool_candidate_id", sa.Integer(), sa.ForeignKey("pool_candidates.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("full_name", sa.String(200)),
        sa.Column("email", sa.String(200)),
        sa.Column("phone", sa.String(50)),
    )
    op.create_table(
        "candidate_documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("pool_candidate_id", sa.Integer(), sa.ForeignKey("pool_candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source", sa.String(200)),
        TS(),
    )
    op.create_table(
        "candidate_document_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("document_id", sa.Integer(), sa.ForeignKey("candidate_documents.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("file_path", sa.Text()),
        sa.Column("file_sha256", sa.String(64), nullable=False),
        sa.Column("file_type", sa.String(10), nullable=False),
        sa.Column("original_filename", sa.String(300)),
        sa.Column("status", sa.String(30), nullable=False, server_default="uploaded"),
        sa.Column("redacted_segments", JSONB(), nullable=False, server_default="[]"),
        sa.Column("injection_suspected", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("parse_warnings", JSONB(), nullable=False, server_default="[]"),
        sa.Column("error", sa.Text()),
        TS(),
    )
    op.create_index("ix_cdv_sha", "candidate_document_versions", ["file_sha256"])
    op.create_table(
        "candidate_profile_versions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("pool_candidate_id", sa.Integer(), sa.ForeignKey("pool_candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("source_version_id", sa.Integer(), sa.ForeignKey("candidate_document_versions.id", ondelete="SET NULL")),
        sa.Column("structured", JSONB(), nullable=False),
        sa.Column("created_by", sa.String(50), nullable=False, server_default="candidate_intelligence"),
        TS(),
    )
    op.create_table(
        "candidate_permissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("pool_candidate_id", sa.Integer(), sa.ForeignKey("pool_candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("scope", sa.String(30)),
        sa.Column("method", sa.String(100)),
        sa.Column("evidence", sa.Text()),
        sa.Column("granted_at", sa.DateTime(timezone=True)),
        sa.Column("expires_at", sa.DateTime(timezone=True)),
        sa.Column("recorded_by", sa.String(50), nullable=False),
        TS(),
    )
    op.create_table(
        "candidate_identity_matches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("new_candidate_id", sa.Integer(), sa.ForeignKey("pool_candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("existing_candidate_id", sa.Integer(), sa.ForeignKey("pool_candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("signals", JSONB(), nullable=False, server_default="[]"),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("resolved_by", sa.String(50)),
        sa.Column("resolved_at", sa.DateTime(timezone=True)),
        TS(),
    )
    op.create_table(
        "candidate_job_matches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("pool_candidate_id", sa.Integer(), sa.ForeignKey("pool_candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("status", sa.String(30), nullable=False, server_default="queued"),
        sa.Column("origin", sa.String(20), nullable=False, server_default="intake"),
        sa.Column("similarity", sa.Float()),
        sa.Column("fit", sa.String(10)),
        sa.Column("reason", sa.Text()),
        sa.Column("quotes", JSONB(), nullable=False, server_default="[]"),
        sa.Column("cv_version_id", sa.Integer(), sa.ForeignKey("candidate_document_versions.id", ondelete="SET NULL")),
        sa.Column("rubric_id", sa.Integer(), sa.ForeignKey("rubrics.id", ondelete="SET NULL")),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("screening_runs.id", ondelete="SET NULL")),
        sa.Column("evaluation_id", sa.String(20), sa.ForeignKey("candidates.id", ondelete="SET NULL")),
        sa.Column("error", sa.Text()),
        TS(), TS("updated_at"),
        sa.UniqueConstraint("pool_candidate_id", "job_id", name="uq_match_candidate_job"),
    )
    op.add_column("candidates", sa.Column("pool_candidate_id", sa.Integer(),
                                          sa.ForeignKey("pool_candidates.id", ondelete="SET NULL")))
    op.add_column("candidates", sa.Column("cv_version_id", sa.Integer(),
                                          sa.ForeignKey("candidate_document_versions.id", ondelete="SET NULL")))
    op.add_column("candidates", sa.Column("match_id", sa.Integer(),
                                          sa.ForeignKey("candidate_job_matches.id", ondelete="SET NULL")))
    op.add_column("candidates", sa.Column("stale", sa.Boolean(), nullable=False, server_default="false"))
    op.create_table(
        "hr_feedback",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("evaluation_id", sa.String(20), sa.ForeignKey("candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("agree", sa.Boolean(), nullable=False),
        sa.Column("reason", sa.Text()),
        sa.Column("criterion_id", sa.String(10)),
        sa.Column("role", sa.String(50), nullable=False),
        TS(),
    )
    op.create_table(
        "candidate_contacts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("pool_candidate_id", sa.Integer(), sa.ForeignKey("pool_candidates.id", ondelete="CASCADE"), nullable=False),
        sa.Column("job_id", sa.Integer(), sa.ForeignKey("jobs.id", ondelete="SET NULL")),
        sa.Column("status", sa.String(30), nullable=False),
        sa.Column("channel", sa.String(50)),
        sa.Column("summary", sa.Text()),
        sa.Column("contacted_at", sa.DateTime(timezone=True)),
        sa.Column("role", sa.String(50), nullable=False),
        TS(),
    )
    op.create_table(
        "workflow_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("type", sa.String(50), nullable=False),
        sa.Column("entity_type", sa.String(30), nullable=False),
        sa.Column("entity_id", sa.String(50), nullable=False),
        sa.Column("payload", JSONB(), nullable=False, server_default="{}"),
        sa.Column("idempotency_key", sa.String(200), nullable=False, unique=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error", sa.Text()),
        sa.Column("result", JSONB(), nullable=False, server_default="{}"),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        TS(),
    )
    op.create_table(
        "agent_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_id", sa.Integer(), sa.ForeignKey("workflow_events.id", ondelete="SET NULL")),
        sa.Column("agent", sa.String(40), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="running"),
        sa.Column("input_ref", sa.String(200)),
        sa.Column("output_summary", sa.Text()),
        sa.Column("error", sa.Text()),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("duration_ms", sa.Integer()),
        TS(),
    )
    op.drop_table("inbox_items")


def _digits(v: str | None) -> str:
    return re.sub(r"\D", "", v or "")[-9:]


def _backfill() -> None:
    conn = op.get_bind()
    q = lambda sql, **kw: conn.execute(sa.text(sql), kw)  # noqa: E731

    # Job lifecycle from the rubric status; JD v1 from the current text.
    for job_id, archived, origin, raw_text in q("SELECT id, archived, origin, raw_text FROM jobs").fetchall():
        statuses = [r[0] for r in q("SELECT status FROM rubrics WHERE job_id=:j ORDER BY version DESC", j=job_id)]
        if archived:
            status = "closed"
        elif "approved_locked" in statuses:
            status = "open"
        elif statuses and statuses[0] == "hr_reviewed":
            status = "pending_approval"
        else:
            status = "draft"
        q("UPDATE jobs SET status=:s WHERE id=:j", s=status, j=job_id)
        if status in ("open", "closed"):
            q("UPDATE jobs SET opened_at=created_at WHERE id=:j", j=job_id)
        jd_id = q("INSERT INTO job_descriptions (job_id, version, text, source, note, created_by) "
                  "VALUES (:j, 1, :t, :src, 'Phiên bản có sẵn trước RE:CRUIT 2.0', 'system') RETURNING id",
                  j=job_id, t=raw_text, src="jd_agent" if origin == "jd_agent" else "upload").scalar()
        # locked rubrics are immutable (DB trigger): only drafts get the link; locked ones derive from JD v1
        q("UPDATE rubrics SET jd_version_id=:d WHERE job_id=:j AND status <> 'approved_locked'", d=jd_id, j=job_id)

    # Existing screenings -> Candidate Pool. One file = one CV version; same email AND phone = one person.
    rows = q("""SELECT c.id, c.run_id, c.file_sha256, c.file_type, c.parse_status, c.created_at, r.job_id, r.rubric_id,
                       i.full_name, i.email, i.phone, i.original_filename, d.redacted_segments, d.structured,
                       d.injection_suspected, c.parse_warnings, (s.candidate_id IS NOT NULL) AS scored
                FROM candidates c JOIN screening_runs r ON r.id = c.run_id
                LEFT JOIN candidate_identities i ON i.candidate_id = c.id
                LEFT JOIN cv_documents d ON d.candidate_id = c.id
                LEFT JOIN candidate_scores s ON s.candidate_id = c.id AND s.run_id = c.run_id
                ORDER BY c.created_at, c.id""").mappings().all()
    if not rows:
        return
    try:
        from app.core.config import get_settings
        upload_dir = Path(get_settings().upload_dir)
    except Exception:
        upload_dir = None

    person_of_sha: dict[str, str] = {}
    first_by_sha: dict[str, dict] = {}
    for r in rows:
        sha = r["file_sha256"]
        if sha in first_by_sha:
            continue
        first_by_sha[sha] = r
        email, phone = (r["email"] or "").strip().lower(), _digits(r["phone"])
        person_of_sha[sha] = f"id:{email}|{phone}" if email and phone else f"sha:{sha}"

    shas_of_person: dict[str, list[str]] = defaultdict(list)
    for sha, key in person_of_sha.items():
        shas_of_person[key].append(sha)

    version_of_sha: dict[str, int] = {}
    pool_of_sha: dict[str, int] = {}
    for key, shas in shas_of_person.items():
        first = first_by_sha[shas[0]]
        pc = q("INSERT INTO pool_candidates (status, created_at) VALUES ('active', :t) RETURNING id", t=first["created_at"]).scalar()
        q("INSERT INTO pool_identities (pool_candidate_id, full_name, email, phone) VALUES (:p, :n, :e, :ph)",
          p=pc, n=first["full_name"], e=first["email"], ph=first["phone"])
        doc = q("INSERT INTO candidate_documents (pool_candidate_id, source, created_at) "
                "VALUES (:p, 'Lượt sàng lọc theo vị trí (hệ thống cũ)', :t) RETURNING id", p=pc, t=first["created_at"]).scalar()
        profile = None
        for n, sha in enumerate(shas, start=1):
            r = first_by_sha[sha]
            path = None
            if upload_dir is not None:
                found = sorted((upload_dir / f"run_{r['run_id']}").glob(f"*_{sha[:12]}.*"))
                path = str(found[0]) if found else None
            ok = r["parse_status"] == "parsed"
            vid = q("""INSERT INTO candidate_document_versions (document_id, version, file_path, file_sha256, file_type,
                       original_filename, status, redacted_segments, injection_suspected, parse_warnings, created_at)
                       VALUES (:d, :v, :p, :s, :ft, :fn, :st, CAST(:seg AS JSONB), :inj, CAST(:w AS JSONB), :t) RETURNING id""",
                    d=doc, v=n, p=path, s=sha, ft=r["file_type"], fn=r["original_filename"],
                    st="pending_permission" if ok else "failed", seg=json.dumps(r["redacted_segments"] or []),
                    inj=bool(r["injection_suspected"]), w=json.dumps(r["parse_warnings"] or []), t=r["created_at"]).scalar()
            version_of_sha[sha], pool_of_sha[sha] = vid, pc
            if r["structured"]:
                q("""INSERT INTO candidate_profile_versions (pool_candidate_id, version, source_version_id, structured, created_at)
                     VALUES (:p, :v, :s, CAST(:j AS JSONB), :t)""", p=pc, v=n, s=vid, j=json.dumps(r["structured"]), t=r["created_at"])
                profile = {"structured": r["structured"], "source_version_id": vid}
        q("UPDATE pool_candidates SET profile=CAST(:j AS JSONB), status=:s WHERE id=:p",
          j=json.dumps(profile) if profile else None,
          s="active" if any(first_by_sha[x]["parse_status"] == "parsed" for x in shas) else "incomplete", p=pc)
        q("""INSERT INTO candidate_permissions (pool_candidate_id, status, evidence, recorded_by)
             VALUES (:p, 'pending', 'Hồ sơ chuyển từ hệ thống cũ; chưa ghi nhận quyền xử lý dữ liệu.', 'system')""", p=pc)

    # Evaluations -> candidate-job matches; older evaluations of the same pair are marked stale.
    latest: dict[tuple[int, int], dict] = {}
    for r in rows:
        sha = r["file_sha256"]
        q("UPDATE candidates SET pool_candidate_id=:p, cv_version_id=:v WHERE id=:c",
          p=pool_of_sha[sha], v=version_of_sha[sha], c=r["id"])
        key = (pool_of_sha[sha], r["job_id"])
        prev = latest.get(key)
        if prev is None or (r["scored"] or not prev["scored"]):
            latest[key] = r
    for (pc, job_id), r in latest.items():
        mid = q("""INSERT INTO candidate_job_matches (pool_candidate_id, job_id, status, origin, cv_version_id, rubric_id,
                   run_id, evaluation_id, reason, created_at)
                   VALUES (:p, :j, :st, 'legacy', :v, :rb, :run, :e, 'HR tải CV trực tiếp cho vị trí (hệ thống cũ).', :t) RETURNING id""",
                p=pc, j=job_id, st="evaluated" if r["scored"] else "error", v=version_of_sha[r["file_sha256"]],
                rb=r["rubric_id"], run=r["run_id"], e=r["id"], t=r["created_at"]).scalar()
        q("UPDATE candidates SET match_id=:m WHERE pool_candidate_id=:p AND run_id IN (SELECT id FROM screening_runs WHERE job_id=:j)",
          m=mid, p=pc, j=job_id)
        q("UPDATE candidates SET stale=true WHERE match_id=:m AND id<>:e", m=mid, e=r["id"])


def upgrade() -> None:
    _schema()
    _backfill()


def downgrade() -> None:
    """Schema only (used to rebuild the test database). Pool, matches, contacts and events are dropped; the
    old screening data stays. Restore a backup to get production data back."""
    for col in ("stale", "match_id", "cv_version_id", "pool_candidate_id"):
        op.drop_column("candidates", col)
    op.drop_column("rubrics", "jd_version_id")
    for table in ("agent_runs", "workflow_events", "candidate_contacts", "hr_feedback", "candidate_job_matches",
                  "candidate_identity_matches", "candidate_permissions", "candidate_profile_versions",
                  "candidate_document_versions", "candidate_documents", "pool_identities", "pool_candidates",
                  "job_descriptions"):
        op.drop_table(table)
    for col in ("review_comment", "conversation", "opened_at", "status"):
        op.drop_column("jobs", col)
    # 0012 created inbox_items; recreate it empty so 0012's own downgrade still works.
    op.create_table(
        "inbox_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("batch_id", sa.String(40), nullable=False),
        sa.Column("file_path", sa.Text(), nullable=False),
        sa.Column("file_sha256", sa.String(64), nullable=False),
        sa.Column("file_type", sa.String(10), nullable=False),
        sa.Column("original_filename", sa.String(300), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="processing"),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("redacted_segments", JSONB(), nullable=False, server_default="[]"),
        sa.Column("injection_suspected", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("embedding", JSONB(), nullable=True),
        sa.Column("routing", JSONB(), nullable=True),
        sa.Column("suggested_job_ids", JSONB(), nullable=False, server_default="[]"),
        sa.Column("run_ids", JSONB(), nullable=False, server_default="[]"),
        sa.Column("autonomy", sa.String(10), nullable=False, server_default="auto"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
