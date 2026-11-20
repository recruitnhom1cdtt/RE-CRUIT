from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.roles import Role, current_role, require_role
from app.db.models import ScreeningRun
from app.db.session import get_db
from app.services import decisions, results, runs

router = APIRouter(prefix="/api/runs", tags=["runs"])

DB = Annotated[Session, Depends(get_db)]

# Test hook: lets tests point background execution at the test database / fake LLM.
execution_overrides: dict = {}


def _get_run(db: Session, run_id: int) -> ScreeningRun:
    run = db.get(ScreeningRun, run_id)
    if run is None:
        raise AppError("run_not_found", "Không tìm thấy lượt sàng lọc.", 404)
    return run


@router.post("")
async def create_run(
    db: DB,
    background: BackgroundTasks,
    rubric_id: Annotated[int, Form()],
    files: Annotated[list[UploadFile], File()],
    _: Annotated[Role, Depends(require_role(Role.hr))],
):
    payload = [(f.filename or "cv", await f.read()) for f in files]
    run, cv_inputs = runs.create_run(db, rubric_id, payload)
    background.add_task(runs.execute_run, run.id, cv_inputs, **execution_overrides)
    return runs.serialize_run(db, run)


@router.get("")
def list_runs(db: DB, _: Annotated[Role, Depends(current_role)], job_id: int | None = None):
    q = select(ScreeningRun).order_by(ScreeningRun.id.desc())
    if job_id is not None:
        q = q.where(ScreeningRun.job_id == job_id)
    return [{"id": r.id, "job_id": r.job_id, "rubric_id": r.rubric_id, "status": r.status.value,
             "created_at": r.created_at} for r in db.execute(q).scalars()]


@router.get("/{run_id}")
def get_run(run_id: int, db: DB, _: Annotated[Role, Depends(current_role)]):
    return runs.serialize_run(db, _get_run(db, run_id))


@router.get("/{run_id}/candidates/{candidate_id}")
def get_candidate(run_id: int, candidate_id: str, db: DB, _: Annotated[Role, Depends(current_role)]):
    return runs.candidate_detail(db, run_id, candidate_id)


@router.get("/{run_id}/identities")
def get_identities(run_id: int, db: DB, role: Annotated[Role, Depends(current_role)]):
    _get_run(db, run_id)
    return runs.identities(db, run_id, role)


@router.get("/{run_id}/results")
def get_results(run_id: int, db: DB, _: Annotated[Role, Depends(current_role)]):
    return results.comparison_view(db, run_id)


@router.get("/{run_id}/radar")
def get_radar(run_id: int, ids: str, db: DB, _: Annotated[Role, Depends(current_role)]):
    return results.radar_view(db, run_id, [i.strip() for i in ids.split(",") if i.strip()])


@router.get("/{run_id}/candidates/{candidate_id}/questions")
def get_questions(run_id: int, candidate_id: str, db: DB, _: Annotated[Role, Depends(current_role)]):
    return results.questions_view(db, run_id, candidate_id)


@router.get("/{run_id}/decisions")
def get_decisions(run_id: int, db: DB, _: Annotated[Role, Depends(current_role)]):
    _get_run(db, run_id)
    return decisions.run_decisions(db, run_id)


class DecisionIn(BaseModel):
    status: str = Field(description="considering | interview | not_suitable | none")
    note: str | None = Field(default=None, max_length=2000)


@router.put("/{run_id}/candidates/{candidate_id}/decision")
def put_decision(run_id: int, candidate_id: str, body: DecisionIn, db: DB, role: Annotated[Role, Depends(current_role)]):
    """Human decision (HR or Hiring Manager). Never set automatically."""
    _get_run(db, run_id)
    return {"candidate_id": candidate_id, "decision": decisions.set_decision(db, run_id, candidate_id, body.status, body.note, role)}


@router.post("/{run_id}/retry-failed")
def retry_failed(run_id: int, db: DB, background: BackgroundTasks, _: Annotated[Role, Depends(require_role(Role.hr))]):
    """Re-screen the CVs of this run that were read but could not be scored (e.g. Gemini outage or quota),
    in a new run with the same locked rubric, using the files stored for the original run."""
    run = _get_run(db, run_id)
    new_run, cv_inputs = runs.create_retry_run(db, run)
    background.add_task(runs.execute_run, new_run.id, cv_inputs, **execution_overrides)
    return runs.serialize_run(db, new_run)


@router.post("/{run_id}/questions")
def regenerate_questions(run_id: int, db: DB, _: Annotated[Role, Depends(require_role(Role.hr))]):
    """(Re)generates interview questions for every scored candidate of a finished run (one LLM call).
    Used for runs made before every candidate got questions, or when the first attempt failed."""
    from app.services.llm import LLMError, get_llm

    run = _get_run(db, run_id)
    if run.status != "completed":
        raise AppError("run_not_completed", "Lượt sàng lọc chưa hoàn tất.", 409)
    llm = execution_overrides.get("llm") or get_llm()
    try:
        n = results.run_copilot(db, llm, run_id)
    except LLMError as exc:
        db.rollback()
        raise AppError(exc.code, str(exc), 502) from exc
    return {"run_id": run_id, "count": n}


@router.delete("/{run_id}/candidates/{candidate_id}")
def delete_candidate(run_id: int, candidate_id: str, db: DB, role: Annotated[Role, Depends(require_role(Role.hr))]):
    """Permanently deletes one CV and everything derived from it (identity, evidence, score, questions)."""
    from app.services import deletion

    deletion.delete_candidate(db, run_id, candidate_id, role)
    return {"deleted": candidate_id}


# ---------------------------------------------------------------- interview stage (AI, verified)
class AnswerIn(BaseModel):
    target_type: str = Field(pattern="^(question|clarification)$")
    target_id: int
    notes: str = Field(min_length=1, max_length=4000)


class RatingIn(BaseModel):
    rating: int | None = Field(default=None, ge=1, le=5)


def _llm():
    from app.services.llm import get_llm
    return execution_overrides.get("llm") or get_llm()


def _llm_call(fn, db):
    from app.services.llm import LLMError
    try:
        return fn()
    except LLMError as exc:
        db.rollback()
        raise AppError(exc.code, str(exc), 502) from exc


@router.get("/{run_id}/candidates/{candidate_id}/clarifications")
def get_clarifications(run_id: int, candidate_id: str, db: DB, _: Annotated[Role, Depends(current_role)]):
    from app.services import interview_ai
    return interview_ai.clarifications_view(db, run_id, candidate_id)


@router.post("/{run_id}/candidates/{candidate_id}/clarifications")
def make_clarifications(run_id: int, candidate_id: str, db: DB, role: Annotated[Role, Depends(current_role)]):
    """AI lists points to clarify in the redacted CV (one LLM call); quotes are validated against the CV."""
    from app.services import interview_ai
    return _llm_call(lambda: interview_ai.generate_clarifications(db, _llm(), run_id, candidate_id, role), db)


@router.get("/{run_id}/candidates/{candidate_id}/answers")
def get_answers(run_id: int, candidate_id: str, db: DB, _: Annotated[Role, Depends(current_role)]):
    from app.services import interview_ai
    return interview_ai.answers_view(db, run_id, candidate_id)


@router.post("/{run_id}/candidates/{candidate_id}/answers")
def evaluate_answer(run_id: int, candidate_id: str, body: AnswerIn, db: DB, role: Annotated[Role, Depends(current_role)]):
    """Interviewer notes -> redacted -> AI judges each answer signal with a quote (validated) ->
    Python suggests a 1-5 rating. One LLM call."""
    from app.services import interview_ai
    return _llm_call(lambda: interview_ai.evaluate_answer(db, _llm(), run_id, candidate_id, body.target_type,
                                                          body.target_id, body.notes, role), db)


@router.put("/{run_id}/candidates/{candidate_id}/answers/{answer_id}/rating")
def rate_answer(run_id: int, candidate_id: str, answer_id: int, body: RatingIn, db: DB,
                role: Annotated[Role, Depends(current_role)]):
    """Final 1-5 rating set by the interviewer (human); null clears it."""
    from app.services import interview_ai
    return interview_ai.set_rating(db, run_id, candidate_id, answer_id, body.rating, role)
