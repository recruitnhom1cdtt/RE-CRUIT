"""Rubric lifecycle (Tracker F09; PROJECT_CONTEXT §7.9).

draft --(HR: hr_review)--> hr_reviewed --(Hiring Manager: approve)--> approved_locked
Editing an hr_reviewed rubric sends it back to draft. A locked rubric is immutable (also
enforced by DB triggers); changes require `new_version`.
"""

from datetime import datetime, timezone

from pydantic import BaseModel, Field, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.nodes.job_analysis import RubricProposal, normalize_weights
from app.core.errors import AppError
from app.core.roles import Role
from app.db.models import AuditEvent, Job, Rubric, RubricCriterionRecord
from app.schemas.common import EvidenceType, Priority, RubricStatus
from app.schemas.rubric import LevelDescriptors, RubricCriterion, RubricDraft
from app.services.normalization import verify_jd_source


class CriterionEdit(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str = Field(min_length=1)
    priority: Priority
    weight_raw: float = Field(gt=0)
    competency_group: str = Field(min_length=1)
    level_descriptors: LevelDescriptors
    accepted_evidence_types: list[EvidenceType] = []
    jd_source: str | None = None  # verified again server-side; the client cannot mark it as verified


class RubricEdit(BaseModel):
    competency_groups: list[str]
    criteria: list[CriterionEdit] = Field(min_length=1)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _audit(db: Session, role: Role, action: str, rubric_id: int) -> None:
    db.add(AuditEvent(actor_role=role.value, action=action, entity_type="rubric", entity_id=str(rubric_id)))


def get_rubric(db: Session, rubric_id: int) -> Rubric:
    rubric = db.get(Rubric, rubric_id)
    if rubric is None:
        raise AppError("rubric_not_found", "Không tìm thấy rubric.", 404)
    return rubric


def get_rubric_status(db: Session, rubric_id: int) -> str | None:
    status = db.execute(select(Rubric.status).where(Rubric.id == rubric_id)).scalar_one_or_none()
    return status.value if status else None


def _next_version(db: Session, job_id: int) -> int:
    return (db.execute(select(func.max(Rubric.version)).where(Rubric.job_id == job_id)).scalar() or 0) + 1


def _criteria_records(draft: RubricDraft) -> list[RubricCriterionRecord]:
    return [
        RubricCriterionRecord(
            criterion_id=c.criterion_id,
            name=c.name,
            description=c.description,
            priority=c.priority,
            weight_raw=c.weight_raw,
            weight_normalized=c.weight_normalized,
            competency_group=c.competency_group,
            level_descriptors=c.level_descriptors.model_dump(),
            accepted_evidence_types=[e.value for e in c.accepted_evidence_types],
            order_index=i,
            jd_source=c.jd_source,
            jd_source_verified=c.jd_source_verified,
        )
        for i, c in enumerate(draft.criteria)
    ]


def create_from_proposal(db: Session, job_id: int, proposal: RubricProposal) -> Rubric:
    rubric = Rubric(
        job_id=job_id,
        version=_next_version(db, job_id),
        status=RubricStatus.draft,
        competency_groups=proposal.draft.competency_groups,
        rationale=proposal.draft.rationale,
        excluded_requirements=[e.model_dump() for e in proposal.excluded_requirements],
        criteria=_criteria_records(proposal.draft),
    )
    db.add(rubric)
    db.flush()
    return rubric


def to_draft(rubric: Rubric) -> RubricDraft:
    return RubricDraft(
        competency_groups=rubric.competency_groups,
        rationale=rubric.rationale,
        criteria=[
            RubricCriterion(
                criterion_id=c.criterion_id,
                name=c.name,
                description=c.description,
                priority=c.priority,
                weight_raw=c.weight_raw,
                weight_normalized=c.weight_normalized,
                competency_group=c.competency_group,
                level_descriptors=LevelDescriptors(**c.level_descriptors),
                accepted_evidence_types=c.accepted_evidence_types,
                jd_source=c.jd_source,
                jd_source_verified=c.jd_source_verified,
            )
            for c in rubric.criteria
        ],
    )


def serialize(rubric: Rubric) -> dict:
    draft = to_draft(rubric)
    return {
        "id": rubric.id,
        "job_id": rubric.job_id,
        "version": rubric.version,
        "status": rubric.status.value,
        "parent_rubric_id": rubric.parent_rubric_id,
        "competency_groups": draft.competency_groups,
        "criteria": [c.model_dump(mode="json") for c in draft.criteria],
        "excluded_requirements": rubric.excluded_requirements or [],
        "rationale": rubric.rationale,
        "hr_reviewed_by_role": rubric.hr_reviewed_by_role,
        "hr_reviewed_at": rubric.hr_reviewed_at,
        "approved_by_role": rubric.approved_by_role,
        "approved_at": rubric.approved_at,
        "created_at": rubric.created_at,
    }


def update(db: Session, rubric_id: int, edit: RubricEdit, role: Role) -> Rubric:
    rubric = get_rubric(db, rubric_id)
    if rubric.status == RubricStatus.approved_locked:
        raise AppError("rubric_locked", "Rubric đã được phê duyệt và khóa. Hãy tạo phiên bản mới để thay đổi.", 409)
    from app.services.protected import RUBRIC_BLOCK_MESSAGE, mentions_protected

    blocked = [c.name for c in edit.criteria if mentions_protected(
        f"{c.name} {c.description} {c.level_descriptors.supported} {c.level_descriptors.partial}")]
    if blocked:
        raise AppError("protected_attribute_criterion", RUBRIC_BLOCK_MESSAGE, 422,
                       {"errors": [f"Tiêu chí “{n}”" for n in blocked]})
    weights = normalize_weights([c.weight_raw for c in edit.criteria])
    job = db.get(Job, rubric.job_id)
    jd_text = job.raw_text if job else ""
    try:
        draft = RubricDraft(
            competency_groups=[g.strip() for g in edit.competency_groups],
            rationale=rubric.rationale,
            criteria=[
                RubricCriterion(
                    criterion_id=f"C{i:02d}",
                    name=c.name.strip(),
                    description=c.description.strip(),
                    priority=c.priority,
                    weight_raw=c.weight_raw,
                    weight_normalized=w,
                    competency_group=c.competency_group.strip(),
                    level_descriptors=c.level_descriptors,
                    accepted_evidence_types=c.accepted_evidence_types,
                    jd_source=(c.jd_source or "").strip() or None,
                    jd_source_verified=verify_jd_source(c.jd_source, jd_text),
                )
                for i, (c, w) in enumerate(zip(edit.criteria, weights), start=1)
            ],
        )
    except ValidationError as exc:
        raise AppError("rubric_invalid", "Rubric không hợp lệ.", 422, {"errors": [e["msg"] for e in exc.errors()]}) from exc

    rubric.criteria.clear()
    db.flush()
    rubric.criteria.extend(_criteria_records(draft))
    rubric.competency_groups = draft.competency_groups
    if rubric.status == RubricStatus.hr_reviewed:
        rubric.status = RubricStatus.draft  # edits invalidate the previous review
        rubric.hr_reviewed_by_role = None
        rubric.hr_reviewed_at = None
        if job is not None and job.status == "pending_approval":
            job.status = "draft"  # the submission is withdrawn: HR must submit again
    _audit(db, role, "rubric_edited", rubric.id)
    db.flush()
    return rubric


def hr_review(db: Session, rubric_id: int, role: Role) -> Rubric:
    rubric = get_rubric(db, rubric_id)
    if rubric.status != RubricStatus.draft:
        raise AppError("invalid_transition", "Chỉ rubric ở trạng thái nháp mới được đánh dấu đã rà soát.", 409)
    rubric.status = RubricStatus.hr_reviewed
    rubric.hr_reviewed_by_role = role.value
    rubric.hr_reviewed_at = _now()
    _audit(db, role, "rubric_hr_reviewed", rubric.id)
    from app.services.agent_log import log_action
    log_action(db, role.value, "rubric_hr_reviewed", rubric.job_id, "rubric", str(rubric.id),
               f"HR rà soát xong rubric v{rubric.version}; chờ Hiring Manager phê duyệt")
    db.flush()
    return rubric


def approve(db: Session, rubric_id: int, role: Role) -> Rubric:
    rubric = get_rubric(db, rubric_id)
    if rubric.status != RubricStatus.hr_reviewed:
        raise AppError("invalid_transition", "Rubric cần được HR rà soát trước khi Hiring Manager phê duyệt.", 409)
    rubric.status = RubricStatus.approved_locked
    rubric.approved_by_role = role.value
    rubric.approved_at = _now()
    _audit(db, role, "rubric_approved_locked", rubric.id)
    from app.services.agent_log import log_action
    log_action(db, role.value, "rubric_approved_locked", rubric.job_id, "rubric", str(rubric.id),
               f"Hiring Manager phê duyệt và khóa rubric v{rubric.version}; vị trí mở nhận CV")
    db.flush()
    return rubric


def new_version(db: Session, rubric_id: int, role: Role) -> Rubric:
    src = get_rubric(db, rubric_id)
    copy = Rubric(
        job_id=src.job_id,
        version=_next_version(db, src.job_id),
        status=RubricStatus.draft,
        parent_rubric_id=src.id,
        competency_groups=list(src.competency_groups),
        rationale=src.rationale,
        excluded_requirements=list(src.excluded_requirements or []),
        criteria=_criteria_records(to_draft(src)),
    )
    db.add(copy)
    db.flush()
    _audit(db, role, "rubric_new_version", copy.id)
    return copy
