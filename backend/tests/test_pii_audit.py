"""F38: the stored-results audit finds fairness wording in model-written text (no PII leak check since the CV
is no longer redacted)."""

import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.models import (
    Candidate, CriterionAssessmentRecord, InterviewQuestionRecord, Job, Rubric, ScreeningRun,
)
from app.services.pii_audit import audit, render_markdown


def _locked_rubric(db: Session) -> Rubric:
    job = Job(title="Audit JD", source_filename="a.docx", raw_text="JD")
    db.add(job)
    db.flush()
    rubric = Rubric(job_id=job.id, version=1, status="draft", competency_groups=[], excluded_requirements=[])
    db.add(rubric)
    db.flush()
    db.execute(text("UPDATE rubrics SET status='approved_locked' WHERE id=:i"), {"i": rubric.id})
    return rubric


def test_audit_flags_fairness_wording_in_model_written_text(test_engine):
    with Session(test_engine) as db:
        rubric = _locked_rubric(db)
        run = ScreeningRun(job_id=rubric.job_id, rubric_id=rubric.id, thread_id=f"t-{uuid.uuid4().hex[:6]}",
                           prompt_versions={})
        db.add(run)
        db.flush()
        cid = db.execute(text("SELECT next_candidate_id()")).scalar()
        db.add(Candidate(id=cid, run_id=run.id, file_sha256="0" * 64, file_type="pdf", parse_status="parsed",
                         parse_warnings=[]))
        db.flush()
        db.add(CriterionAssessmentRecord(run_id=run.id, candidate_id=cid, criterion_id="C01", status="missing",
                                         rationale="Ứng viên còn trẻ tuổi nên thiếu kinh nghiệm"))
        db.add(CriterionAssessmentRecord(run_id=run.id, candidate_id=cid, criterion_id="C02", status="supported",
                                         rationale="Có dự án SQL cụ thể"))
        # A question blocked by the guardrail is never shown, so it is not reported.
        db.add(InterviewQuestionRecord(run_id=run.id, candidate_id=cid, criterion_id="C01",
                                       question="Bạn quê ở Nam Định phải không?", guardrail_passed=False))
        db.commit()

        report = audit(db, [run.id])
        assert report.candidates_checked == 1
        assert [(f.field, f.location) for f in report.findings] == [("age", "criterion_assessments.rationale")]
        md = render_markdown(report)
        assert "Kiểm tra công bằng" in md and "criterion_assessments.rationale" in md
