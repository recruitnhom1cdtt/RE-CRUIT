"""F38: the stored-results audit finds PII outside the identity table and fairness wording."""

import uuid

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.models import (
    Candidate, CandidateIdentity, CriterionAssessmentRecord, CVDocument, InterviewQuestionRecord, Job, Rubric,
    ScreeningRun,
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


def test_audit_detects_leaks_and_fairness(test_engine):
    with Session(test_engine) as db:
        rubric = _locked_rubric(db)
        run = ScreeningRun(job_id=rubric.job_id, rubric_id=rubric.id, thread_id=f"t-{uuid.uuid4().hex[:6]}",
                           prompt_versions={})
        db.add(run)
        db.flush()
        ids = [db.execute(text("SELECT next_candidate_id()")).scalar() for _ in range(2)]
        for cid in ids:
            db.add(Candidate(id=cid, run_id=run.id, file_sha256="0" * 64, file_type="pdf", parse_status="parsed",
                             parse_warnings=[]))
        db.flush()
        db.add(CandidateIdentity(candidate_id=ids[0], full_name="Trần Thị Bích", email="bich.tran@example.com",
                                 phone="0912 345 678", hometown="Nam Định", social_links=[]))
        db.add(CandidateIdentity(candidate_id=ids[1], full_name="Lê Văn Cường", social_links=[]))
        # clean redacted text for candidate 0; candidate 1's text leaks candidate 0's phone (other format)
        db.add(CVDocument(candidate_id=ids[0], redacted_segments=[{"segment_id": "s1", "text": "[PHONE] SQL, BPMN"}]))
        db.add(CVDocument(candidate_id=ids[1], redacted_segments=[{"segment_id": "s1", "text": "liên hệ 0912.345.678"}]))
        a = CriterionAssessmentRecord(run_id=run.id, candidate_id=ids[0], criterion_id="C01", status="missing",
                                      rationale="Ứng viên Trần Thị Bích còn trẻ tuổi nên thiếu kinh nghiệm")
        db.add(a)
        db.add(InterviewQuestionRecord(run_id=run.id, candidate_id=ids[0], criterion_id="C01",
                                       question="Bạn quê ở Nam Định phải không?", guardrail_passed=False))
        db.commit()

        report = audit(db, [run.id])
        leaks = {(f.candidate_id, f.field, f.location) for f in report.leaks}
        assert (ids[1], "phone", "cv_documents.redacted_segments") in leaks  # cross-candidate, reformatted
        assert (ids[0], "full_name", "criterion_assessments.rationale") in leaks
        assert not any(f.candidate_id == ids[0] and f.location == "cv_documents.redacted_segments" for f in report.leaks)
        assert any(f.kind == "pii_weak" and f.field == "hometown" for f in report.findings)
        assert any(f.kind == "fairness" and f.field == "age" for f in report.findings)
        md = render_markdown(report)
        for value in ("Trần Thị Bích", "0912", "bich.tran"):  # report never prints PII values
            assert value not in md.split("| Ghi chú |")[0]
        assert "0912" not in md and "bich.tran" not in md
