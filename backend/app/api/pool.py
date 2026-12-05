"""Candidate Pool, matches, HR feedback and contact history."""

from typing import Annotated

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.roles import Role, current_role, require_role
from app.db.models import AuditEvent
from app.db.session import get_db
from app.services import hr_actions, matching, pool

router = APIRouter(tags=["pool"])
DB = Annotated[Session, Depends(get_db)]
HR = Annotated[Role, Depends(require_role(Role.hr))]
ANY = Annotated[Role, Depends(current_role)]


# ---------------------------------------------------------------- candidates
@router.post("/api/candidates/upload")
async def upload(db: DB, role: HR, files: Annotated[list[UploadFile], File()],
                 source: Annotated[str | None, Form()] = None):
    """HR uploads CVs received in a recruiting process; the agents read, normalize and match them."""
    payload = [(f.filename or "cv", await f.read()) for f in files]
    return pool.upload(db, payload, role, source)


@router.get("/api/candidates")
def list_candidates(db: DB, role: HR, status: str | None = None, q: str | None = None,
                    skill: str | None = None, experience: str | None = None, education: str | None = None,
                    page: int = 1, page_size: int = 20, cv_status: str | None = None):
    """Search and filter the pool (keyword, skill, experience, education, status), paged in the database."""
    db.add(AuditEvent(actor_role=role.value, action="pii_mapping_viewed", entity_type="pool", entity_id="list"))
    db.commit()
    page, page_size = max(1, page), min(max(1, page_size), 100)
    rows, total = pool.list_candidates(db, role, status, q, skill=skill, experience=experience, education=education,
                                       page=page, page_size=page_size, cv_status=cv_status)
    return {"items": rows, "total": total, "page": page, "page_size": page_size}


@router.get("/api/candidates/stats")
def stats(db: DB, _: ANY):
    return pool.pool_stats(db)


@router.get("/api/candidates/identity-matches")
def identity_matches(db: DB, role: HR):
    return pool.pending_identity_matches(db, role)


@router.get("/api/candidates/{pc_id}")
def get_candidate(pc_id: int, db: DB, role: HR):
    """Candidate Pool detail (identity, CVs, contacts, HR notes): HR only, checked here, not just hidden in the UI."""
    db.add(AuditEvent(actor_role=role.value, action="pii_mapping_viewed", entity_type="pool_candidate", entity_id=str(pc_id)))
    db.commit()
    return pool.detail(db, pc_id, role)


class IdentityEditIn(BaseModel):
    full_name: str | None = Field(default=None, max_length=200)
    email: str | None = Field(default=None, max_length=200)
    phone: str | None = Field(default=None, max_length=50)


@router.patch("/api/candidates/{pc_id}")
def edit_candidate(pc_id: int, body: IdentityEditIn, db: DB, role: HR):
    """Edit the candidate's contact details (name, email, phone). Only the fields sent are changed."""
    pool.edit_identity(db, pc_id, body.model_dump(exclude_unset=True), role)
    return pool.detail(db, pc_id, role)


@router.delete("/api/candidates/{pc_id}")
def delete_candidate(pc_id: int, db: DB, role: HR):
    """Permanently delete a candidate and all of their CVs, profiles, matches, evaluations and contacts."""
    from app.services import deletion

    return deletion.delete_pool_candidate(db, pc_id, role)


class StatusIn(BaseModel):
    action: str  # restrict | archive | reactivate
    reason: str | None = Field(default=None, max_length=1000)


@router.post("/api/candidates/{pc_id}/status")
def change_status(pc_id: int, body: StatusIn, db: DB, role: HR):
    """Restrict (valid request / company policy), archive, or reactivate a candidate."""
    pool.change_status(db, pc_id, body.action, body.reason, role)
    return pool.detail(db, pc_id, role)


@router.post("/api/candidates/{pc_id}/process")
def process(pc_id: int, db: DB, role: HR):
    """Process a CV that is waiting (queued)."""
    pool.request_processing(db, pc_id, role)
    return pool.detail(db, pc_id, role)


class ProfileIn(BaseModel):
    structured: dict
    note: str = Field(min_length=3, max_length=1000)


@router.post("/api/candidates/{pc_id}/profile")
def edit_profile(pc_id: int, body: ProfileIn, db: DB, role: HR):
    """HR corrects extracted data: a new profile version (created_by=hr, with the reason); history is kept."""
    pool.edit_profile(db, pc_id, body.structured, body.note, role)
    return pool.detail(db, pc_id, role)


@router.post("/api/candidates/{pc_id}/profile/review-conflicts")
def review_conflicts(pc_id: int, db: DB, role: HR):
    pool.review_conflicts(db, pc_id, role)
    return pool.detail(db, pc_id, role)


class IdentityIn(BaseModel):
    same_person: bool


@router.post("/api/candidates/identity-matches/{match_id}")
def resolve_identity(match_id: int, body: IdentityIn, db: DB, role: HR):
    im = pool.resolve_identity_match(db, match_id, body.same_person, role)
    keep = im.existing_candidate_id if body.same_person else im.new_candidate_id
    return {"status": im.status, "pool_candidate_id": keep}


@router.get("/api/candidates/{pc_id}/cv-versions/{version_id}/redacted")
def redacted_text(pc_id: int, version_id: int, db: DB, role: HR):
    return pool.redacted_text(db, pc_id, version_id)


class PIIReviewIn(BaseModel):
    extra_terms: list[str] = Field(default_factory=list, max_length=30)


@router.post("/api/candidates/{pc_id}/cv-versions/{version_id}/pii-review")
def confirm_pii_review(pc_id: int, version_id: int, body: PIIReviewIn, db: DB, role: HR):
    return pool.confirm_pii_review(db, pc_id, version_id, body.extra_terms, role)


@router.post("/api/candidates/{pc_id}/matching")
def request_matching(pc_id: int, db: DB, role: HR):
    matching.request_matching(db, pc_id, role)
    return {"ok": True}


class ContactIn(BaseModel):
    job_id: int | None = None
    status: str
    channel: str | None = Field(default=None, max_length=50)
    summary: str | None = Field(default=None, max_length=2000)


@router.post("/api/candidates/{pc_id}/contacts")
def add_contact(pc_id: int, body: ContactIn, db: DB, role: HR):
    return hr_actions.add_contact(db, pc_id, body.job_id, body.status, role, body.channel, body.summary)


# ---------------------------------------------------------------- matches
@router.get("/api/matches")
def list_matches(db: DB, role: ANY, status: str | None = None, job_id: int | None = None):
    db.add(AuditEvent(actor_role=role.value, action="pii_mapping_viewed", entity_type="matches", entity_id="list"))
    db.commit()
    return matching.list_matches(db, role, job_id=job_id, status=status)


@router.post("/api/matches/{match_id}/evaluate")
def evaluate(match_id: int, db: DB, role: HR):
    m = matching.request_evaluation(db, match_id, role)
    return matching.serialize(db, m, role)


# ---------------------------------------------------------------- feedback on an evaluation
class FeedbackIn(BaseModel):
    agree: bool
    reason: str | None = Field(default=None, max_length=2000)
    reason_category: str | None = Field(default=None, max_length=30)
    criterion_id: str | None = Field(default=None, max_length=10)


@router.get("/api/evaluations/{evaluation_id}/feedback")
def get_feedback(evaluation_id: str, db: DB, role: ANY):
    rows = hr_actions.feedback_for(db, evaluation_id)
    if role != Role.hr:  # HR's written notes stay internal; the Hiring Manager sees agree / disagree only
        rows = [{**r, "reason": None} if r.get("role") == Role.hr.value else r for r in rows]
    return rows


@router.post("/api/evaluations/{evaluation_id}/feedback")
def add_feedback(evaluation_id: str, body: FeedbackIn, db: DB, role: ANY):
    return hr_actions.add_feedback(db, evaluation_id, body.agree, body.reason, role, body.criterion_id,
                                   body.reason_category)


@router.get("/api/evaluations/{evaluation_id}/link")
def evaluation_link(evaluation_id: str, db: DB, role: ANY):
    """Which pool candidate, CV version and match an evaluation belongs to (for the evaluation page)."""
    from app.db.models import Candidate, CandidateJobMatch
    from app.core.errors import AppError

    ev = db.get(Candidate, evaluation_id)
    if ev is None:
        raise AppError("evaluation_not_found", "Không tìm thấy kết quả đánh giá.", 404)
    m = db.get(CandidateJobMatch, ev.match_id) if ev.match_id else None
    return {"evaluation_id": ev.id, "stale": ev.stale, "pool_candidate_id": ev.pool_candidate_id,
            "candidate_code": pool.code(ev.pool_candidate_id) if ev.pool_candidate_id else None,
            "cv_version_id": ev.cv_version_id, "match": matching.serialize(db, m, role) if m else None,
            "contacts": [c for c in hr_actions.list_contacts(db) if c["pool_candidate_id"] == ev.pool_candidate_id]
            if ev.pool_candidate_id and role == Role.hr else []}


@router.get("/api/contacts")
def list_contacts(db: DB, role: HR, status: str | None = None, job_id: int | None = None):
    return hr_actions.list_contacts(db, status, job_id)
