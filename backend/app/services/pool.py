"""Candidate Pool (process B): CV upload, data-processing permissions, identity resolution, CV versions and
normalized profiles (Candidate Intelligence Agent).

Rules kept here: an upload is not consent (BR05); Pending/Declined/Expired/Revoked CVs are never matched
(BR04, BR06); a name alone never merges two people (BR09); a new CV is a new version (BR10); the profile keeps
its source version and time (BR11). Only redacted text ever reaches the LLM.
"""

import hashlib
import io
import re
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.agents.nodes.cv_parsing import process_cv, structure_cv
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.roles import Role
from app.db.models import (
    Candidate,
    CandidateContact,
    CandidateDocumentRecord,
    CandidateDocumentVersion,
    CandidateIdentityMatch,
    CandidateJobMatch,
    CandidatePermission,
    CandidateProfileVersion,
    CandidateScoreRecord,
    HRFeedback,
    Job,
    PoolCandidate,
    PoolIdentity,
)
from app.schemas.common import ParseStatus
from app.schemas.cv import CVSegment
from app.services import orchestrator
from app.services.agent_log import log_action
from app.services.normalization import normalize_for_match

MAX_FILES = 20
PERMISSION_STATUSES = ("pending", "granted", "declined", "expired", "revoked")
SCOPES = ("current_openings", "talent_pool")
PERMISSION_VI = {"pending": "Chờ xác nhận", "granted": "Đã đồng ý", "declined": "Từ chối", "expired": "Hết hạn",
                 "revoked": "Đã rút lại"}
SCOPE_VI = {"current_openings": "Các vị trí đang mở", "talent_pool": "Cả vị trí trong tương lai (Talent Pool)"}
CANDIDATE_STATUS_VI = {"incomplete": "Chưa đủ dữ liệu", "active": "Hoạt động", "needs_review": "Cần HR xác minh",
                       "restricted": "Hạn chế xử lý", "archived": "Lưu trữ"}
VERSION_STATUS_VI = {"uploaded": "Đã tải lên", "pending_permission": "Chờ xác nhận quyền", "queued": "Chờ xử lý",
                     "processing": "Đang xử lý", "completed": "Hoàn tất", "needs_review": "Cần HR xem",
                     "failed": "Không đọc được", "restricted": "Hạn chế", "deleted": "Đã xóa"}


def code(pc_id: int) -> str:
    return f"UV-{pc_id:04d}"


def _now() -> datetime:
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------- permissions
def current_permission(db: Session, pc_id: int) -> CandidatePermission | None:
    return db.execute(select(CandidatePermission).where(CandidatePermission.pool_candidate_id == pc_id)
                      .order_by(CandidatePermission.id.desc()).limit(1)).scalar_one_or_none()


def permission_state(perm: CandidatePermission | None) -> str:
    if perm is None:
        return "pending"
    if perm.status == "granted" and perm.expires_at and perm.expires_at < _now():
        return "expired"
    return perm.status


def can_match(perm: CandidatePermission | None, job: Job) -> bool:
    """Matching is allowed only inside the recorded purpose: `talent_pool` covers any open position;
    `current_openings` covers positions that were already open when the permission was given."""
    if permission_state(perm) != "granted":
        return False
    if perm.scope == "talent_pool":
        return True
    opened = job.opened_at or job.created_at
    return perm.scope == "current_openings" and perm.granted_at is not None and opened <= perm.granted_at


def record_permission(db: Session, pc_id: int, status: str, role: Role, scope: str | None = None,
                      method: str | None = None, evidence: str | None = None,
                      expires_at: datetime | None = None, emit: bool = True) -> CandidatePermission:
    pc = get_candidate(db, pc_id)
    if status not in PERMISSION_STATUSES:
        raise AppError("invalid_permission", "Trạng thái quyền không hợp lệ.", 400)
    if status == "granted":
        if scope not in SCOPES:
            raise AppError("scope_required", "Cần chọn phạm vi mục đích được đồng ý.", 400)
        if not (method or "").strip():
            raise AppError("method_required", "Cần ghi phương thức ứng viên đồng ý (email, biểu mẫu...).", 400)
    before = permission_state(current_permission(db, pc_id))
    perm = CandidatePermission(pool_candidate_id=pc_id, status=status, scope=scope if status == "granted" else None,
                               method=(method or "").strip()[:100] or None, evidence=(evidence or "").strip() or None,
                               granted_at=_now() if status == "granted" else None, expires_at=expires_at,
                               recorded_by=role.value)
    db.add(perm)
    db.flush()
    log_action(db, role.value, "permission_recorded", None, "pool_candidate", str(pc_id),
               f"{code(pc_id)}: quyền xử lý dữ liệu → {PERMISSION_VI[status]}"
               + (f" ({SCOPE_VI[scope]})" if status == "granted" else ""))
    if status in ("declined", "revoked", "expired"):
        pc.status = "restricted"
    elif pc.status == "restricted":
        pc.status = "active" if pc.profile else "incomplete"
    if not emit:
        db.commit()
        return perm
    if status == "granted":
        orchestrator.emit(db, "permission_granted", "pool_candidate", pc_id, {"permission_id": perm.id},
                          key=f"permission_granted:{perm.id}")
    elif before == "granted" and status != "granted":
        orchestrator.emit(db, "permission_revoked", "pool_candidate", pc_id, {"status": status},
                          key=f"permission_revoked:{perm.id}")
    else:
        db.commit()
    return perm


# ---------------------------------------------------------------- upload
def upload(db: Session, files: list[tuple[str, bytes]], role: Role, source: str | None,
           permission: dict | None) -> list[dict]:
    """Stores each file as a new CV version of a provisional candidate and emits `cv_uploaded`; the
    Candidate Intelligence Agent then reads it and resolves who it belongs to."""
    settings = get_settings()
    if not files:
        raise AppError("no_files", "Chưa chọn CV nào.", 400)
    if len(files) > MAX_FILES:
        raise AppError("too_many_files", f"Tối đa {MAX_FILES} CV mỗi lần tải.", 400)
    folder = Path(settings.upload_dir) / "pool" / uuid.uuid4().hex[:10]
    folder.mkdir(parents=True, exist_ok=True)
    out = []
    for i, (name, data) in enumerate(files, start=1):
        ext = Path(name).suffix.lower().lstrip(".")
        if ext not in ("pdf", "docx"):
            out.append({"filename": name, "status": "rejected", "message": "Chỉ nhận PDF hoặc DOCX."})
            continue
        if len(data) > settings.max_upload_mb * 1024 * 1024:
            out.append({"filename": name, "status": "rejected", "message": f"Vượt quá {settings.max_upload_mb} MB."})
            continue
        if not content_matches(ext, data):
            out.append({"filename": name, "status": "rejected",
                        "message": f"Nội dung file không phải {ext.upper()} thật (chỉ đổi đuôi file?)."})
            continue
        sha = hashlib.sha256(data).hexdigest()
        same = db.execute(select(CandidateDocumentVersion, CandidateDocumentRecord.pool_candidate_id)
                          .join(CandidateDocumentRecord, CandidateDocumentRecord.id == CandidateDocumentVersion.document_id)
                          .where(CandidateDocumentVersion.file_sha256 == sha).limit(1)).first()
        if same is not None:
            out.append({"filename": name, "status": "duplicate", "pool_candidate_id": same[1],
                        "message": f"File này đã có trong kho ({code(same[1])}); không tạo bản trùng."})
            continue
        path = folder / f"{i:02d}_{sha[:12]}.{ext}"
        path.write_bytes(data)
        pc = PoolCandidate(status="incomplete")
        db.add(pc)
        db.flush()
        doc = CandidateDocumentRecord(pool_candidate_id=pc.id, source=(source or "").strip()[:200] or None)
        db.add(doc)
        db.flush()
        ver = CandidateDocumentVersion(document_id=doc.id, version=1, file_path=str(path), file_sha256=sha,
                                       file_type=ext, original_filename=name[:300], status="uploaded")
        db.add(ver)
        db.flush()
        if permission and permission.get("status") == "granted":
            record_permission(db, pc.id, "granted", role, permission.get("scope"), permission.get("method"),
                              permission.get("evidence"), emit=False)
        else:
            db.add(CandidatePermission(pool_candidate_id=pc.id, status="pending", recorded_by=role.value,
                                       evidence="Chưa ghi nhận quyền khi tải CV."))
        log_action(db, role.value, "cv_uploaded", None, "cv_version", str(ver.id),
                   f"Tải CV vào kho ứng viên ({code(pc.id)})")
        orchestrator.emit(db, "cv_uploaded", "cv_version", ver.id, {"pool_candidate_id": pc.id},
                          key=f"cv_uploaded:{ver.id}")
        out.append({"filename": name, "status": "uploaded", "pool_candidate_id": pc.id, "cv_version_id": ver.id})
    return out


def content_matches(ext: str, data: bytes) -> bool:
    """Check the real file type, not only the extension: PDF starts with %PDF-, DOCX is a zip with
    word/document.xml."""
    if ext == "pdf":
        return data[:1024].lstrip().startswith(b"%PDF-")
    if ext == "docx":
        if not data.startswith(b"PK\x03\x04"):
            return False
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                return "word/document.xml" in z.namelist()
        except zipfile.BadZipFile:
            return False
    return False


# ---------------------------------------------------------------- identity
def _norm_email(v: str | None) -> str:
    return (v or "").strip().lower()


def _norm_phone(v: str | None) -> str:
    return re.sub(r"\D", "", v or "")[-9:]


def _norm_name(v: str | None) -> str:
    return " ".join(normalize_for_match(v or "").split())


def find_identity(db: Session, pc_id: int, identity: dict) -> tuple[int | None, str | None, list[str]]:
    """(existing candidate, "strong" | "weak" | None, signals). Strong = same email AND phone; weak = one of
    them (HR verifies); a shared name alone is ignored."""
    email, phone, name = _norm_email(identity.get("email")), _norm_phone(identity.get("phone")), _norm_name(identity.get("full_name"))
    best, best_kind, best_signals = None, None, []
    for other in db.execute(select(PoolIdentity).where(PoolIdentity.pool_candidate_id != pc_id)).scalars():
        signals = []
        if email and _norm_email(other.email) == email:
            signals.append("email")
        if phone and _norm_phone(other.phone) == phone:
            signals.append("phone")
        if name and _norm_name(other.full_name) == name:
            signals.append("name")
        if not signals or signals == ["name"]:
            continue  # a shared name alone is not evidence of the same person (BR09)
        kind = "strong" if {"email", "phone"} <= set(signals) else "weak"
        if best_kind != "strong" and (kind == "strong" or len(signals) > len(best_signals)):
            best, best_kind, best_signals = other.pool_candidate_id, kind, signals
    return best, best_kind, best_signals


def _move_document(db: Session, src_pc: PoolCandidate, dst_pc_id: int) -> None:
    """Attach the provisional candidate's documents/versions to the existing person as new versions."""
    dst_doc = db.execute(select(CandidateDocumentRecord).where(CandidateDocumentRecord.pool_candidate_id == dst_pc_id)
                         .order_by(CandidateDocumentRecord.id)).scalars().first()
    for doc in db.execute(select(CandidateDocumentRecord).where(CandidateDocumentRecord.pool_candidate_id == src_pc.id)).scalars().all():
        if dst_doc is None:
            doc.pool_candidate_id = dst_pc_id
            dst_doc = doc
            continue
        last = db.execute(select(func.max(CandidateDocumentVersion.version))
                          .where(CandidateDocumentVersion.document_id == dst_doc.id)).scalar() or 0
        for v in db.execute(select(CandidateDocumentVersion).where(CandidateDocumentVersion.document_id == doc.id)
                            .order_by(CandidateDocumentVersion.id)).scalars().all():
            last += 1
            v.document_id, v.version = dst_doc.id, last
        db.flush()
        db.delete(doc)
    # A permission recorded at upload is about this person: keep it on the existing candidate.
    perm = current_permission(db, src_pc.id)
    if perm is not None and perm.status == "granted":
        db.add(CandidatePermission(pool_candidate_id=dst_pc_id, status=perm.status, scope=perm.scope, method=perm.method,
                                   evidence=perm.evidence, granted_at=perm.granted_at, expires_at=perm.expires_at,
                                   recorded_by=perm.recorded_by))
    for model in (Candidate, CandidateContact, CandidateJobMatch, CandidateProfileVersion):
        for row in db.execute(select(model).where(model.pool_candidate_id == src_pc.id)).scalars():
            row.pool_candidate_id = dst_pc_id
    db.flush()
    db.delete(src_pc)
    db.flush()


def latest_version(db: Session, pc_id: int) -> CandidateDocumentVersion | None:
    return db.execute(select(CandidateDocumentVersion)
                      .join(CandidateDocumentRecord, CandidateDocumentRecord.id == CandidateDocumentVersion.document_id)
                      .where(CandidateDocumentRecord.pool_candidate_id == pc_id,
                             CandidateDocumentVersion.status.notin_(("failed", "deleted")))
                      .order_by(CandidateDocumentVersion.created_at.desc(), CandidateDocumentVersion.id.desc())
                      .limit(1)).scalar_one_or_none()


def candidate_of_version(db: Session, version_id: int) -> int:
    return db.execute(select(CandidateDocumentRecord.pool_candidate_id)
                      .join(CandidateDocumentVersion, CandidateDocumentVersion.document_id == CandidateDocumentRecord.id)
                      .where(CandidateDocumentVersion.id == version_id)).scalar_one()


@orchestrator.handler("cv_uploaded")
def on_cv_uploaded(db: Session, ev, c: orchestrator.Ctx) -> dict:
    """Candidate Intelligence, step 1 (no AI): read the file, redact PII, decide who the CV belongs to."""
    ver = db.get(CandidateDocumentVersion, int(ev.entity_id))
    pc_id = candidate_of_version(db, ver.id)
    with orchestrator.agent_run(db, "candidate_intelligence", ev.id, f"cv_version:{ver.id}") as run:
        outcome = process_cv(None, ver.original_filename or ver.file_path, Path(ver.file_path).read_bytes())
        if outcome.parse.status != ParseStatus.parsed or outcome.redaction is None:
            ver.status, ver.error = "failed", outcome.parse.error_message or "Không đọc được nội dung CV."
            run.output_summary = f"Không đọc được CV: {ver.error}"
            return {"status": "failed"}
        ver.redacted_segments = [s.model_dump() for s in outcome.redaction.segments]
        ver.injection_suspected = bool(outcome.injection)
        ver.parse_warnings = [w.value for w in outcome.warnings]
        ident = outcome.redaction.identity or {}
        db.add(PoolIdentity(pool_candidate_id=pc_id, full_name=(ident.get("full_name") or None),
                            email=ident.get("email") or None, phone=(str(ident.get("phone"))[:50] if ident.get("phone") else None)))
        db.flush()
        other, kind, signals = find_identity(db, pc_id, ident)
        pc = db.get(PoolCandidate, pc_id)
        if kind == "strong":
            _move_document(db, pc, other)
            pc_id = other
            pc = db.get(PoolCandidate, pc_id)
            run.output_summary = f"CV mới là phiên bản mới của {code(other)} (trùng email và số điện thoại)."
            log_action(db, "candidate_intelligence", "cv_version_attached", None, "pool_candidate", str(other),
                       run.output_summary)
            # Older evaluations of this person are now based on an older CV (BR13): keep them, mark stale.
            for m in db.execute(select(CandidateJobMatch).where(CandidateJobMatch.pool_candidate_id == other,
                                                                CandidateJobMatch.status == "evaluated")).scalars():
                m.status = "stale"
            for e in db.execute(select(Candidate).where(Candidate.pool_candidate_id == other)).scalars():
                e.stale = True
        elif kind == "weak":
            db.add(CandidateIdentityMatch(new_candidate_id=pc_id, existing_candidate_id=other, signals=signals))
            pc.status, ver.status = "needs_review", "needs_review"
            run.output_summary = (f"{code(pc_id)} có thể trùng {code(other)} (trùng: {', '.join(signals)}). "
                                  "Không tự gộp; chờ HR xác minh.")
            log_action(db, "candidate_intelligence", "identity_needs_review", None, "pool_candidate", str(pc_id),
                       run.output_summary)
            return {"status": "needs_review", "pool_candidate_id": pc_id}
        else:
            pc.status = "active"
            run.output_summary = f"Tạo hồ sơ ứng viên mới {code(pc_id)}."
        db.commit()
    return _after_identity(db, pc_id, c)


def _after_identity(db: Session, pc_id: int, c) -> dict:
    perm = current_permission(db, pc_id)
    ver = latest_version(db, pc_id)
    if permission_state(perm) != "granted":
        if ver is not None:
            ver.status = "pending_permission"
        db.commit()
        return {"status": "pending_permission", "pool_candidate_id": pc_id}
    if ver is not None:
        ver.status = "queued"
    db.commit()
    return analyze(db, pc_id, c)


def analyze(db: Session, pc_id: int, c, event_id: int | None = None) -> dict:
    """Candidate Intelligence, step 2 (permission granted): normalize the latest CV with the LLM (redacted text),
    store a profile version with its source, embed it, then hand over to matching."""
    ver = latest_version(db, pc_id)
    if ver is None:
        return {"status": "no_cv"}
    pc = db.get(PoolCandidate, pc_id)
    existing = db.execute(select(CandidateProfileVersion).where(CandidateProfileVersion.pool_candidate_id == pc_id,
                                                                CandidateProfileVersion.source_version_id == ver.id)
                          .order_by(CandidateProfileVersion.version.desc()).limit(1)).scalar_one_or_none()
    if existing is not None and existing.structured:
        # This CV version was already normalized (e.g. moved from the old system): reuse, no new AI call.
        pc.profile = {"structured": existing.structured, "source_version_id": ver.id,
                      "analyzed_at": (pc.profile or {}).get("analyzed_at") or _now().isoformat()}
        if pc.status != "needs_review":
            pc.status = "active"
        ver.status = "completed"
        db.commit()
    if ver.status != "completed" or not pc.profile or pc.profile.get("source_version_id") != ver.id:
        with orchestrator.agent_run(db, "candidate_intelligence", event_id, f"cv_version:{ver.id}") as run:
            ver.status = "processing"
            db.commit()
            segments = [CVSegment(**s) for s in ver.redacted_segments]
            structured = None
            if c.llm is not None and get_settings().structure_cv_enabled:
                structured, _ = structure_cv(c.llm, segments)
            data = structured.model_dump() if structured else {}
            n = (db.execute(select(func.max(CandidateProfileVersion.version))
                            .where(CandidateProfileVersion.pool_candidate_id == pc_id)).scalar() or 0) + 1
            prev = latest_profile(db, pc_id)
            conflicts = profile_conflicts(prev.structured, data) if prev is not None and prev.source_version_id != ver.id else None
            db.add(CandidateProfileVersion(pool_candidate_id=pc_id, version=n, source_version_id=ver.id, structured=data,
                                           conflicts=conflicts))
            if conflicts:
                log_action(db, "candidate_intelligence", "profile_conflicts", None, "pool_candidate", str(pc_id),
                           f"{code(pc_id)}: CV mới không nhắc lại {_conflict_count(conflicts)} thông tin của hồ sơ cũ; "
                           "giữ nguyên, chờ HR xem lại.")
            embedding = None
            if c.embedder is not None:
                try:
                    from app.services.routing import EMBED_CHARS
                    embedding = c.embedder.embed(["\n".join(s.text for s in segments)[:EMBED_CHARS]])[0]
                except Exception:
                    embedding = None
            pc = db.get(PoolCandidate, pc_id)
            pc.profile = {"structured": data, "source_version_id": ver.id, "analyzed_at": _now().isoformat()}
            pc.embedding = embedding or pc.embedding
            if pc.status != "needs_review":
                pc.status = "active"
            ver.status = "completed"
            run.output_summary = (f"Chuẩn hóa hồ sơ {code(pc_id)} từ CV phiên bản {ver.version}: "
                                  f"{len(data.get('experience', []))} kinh nghiệm, {len(data.get('skills', []))} kỹ năng.")
            db.commit()
    orchestrator.emit(db, "candidate_profile_created", "pool_candidate", pc_id, {"cv_version_id": ver.id},
                      key=f"candidate_profile_created:{pc_id}:{ver.id}:{uuid.uuid4().hex[:6]}")
    return {"status": "analyzed", "pool_candidate_id": pc_id, "cv_version_id": ver.id}


# ---------------------------------------------------------------- profile versions (HR review)
PROFILE_KEYS = ("summary", "skills", "experience", "education", "projects")


def latest_profile(db: Session, pc_id: int) -> CandidateProfileVersion | None:
    return db.execute(select(CandidateProfileVersion).where(CandidateProfileVersion.pool_candidate_id == pc_id)
                      .order_by(CandidateProfileVersion.version.desc()).limit(1)).scalar_one_or_none()


def _item_label(item) -> str:
    if isinstance(item, dict):
        keys = ("title", "organization", "degree", "institution", "name", "period")
        return " · ".join(str(item[k]) for k in keys if item.get(k))
    return str(item)


def profile_conflicts(old: dict | None, new: dict | None) -> dict | None:
    """Information in the previous profile that the new CV no longer mentions. Old information is never
    deleted automatically; HR looks at it (versions keep both)."""
    old, new = old or {}, new or {}
    out = {}
    for key in ("skills", "experience", "education"):
        new_labels = {normalize_for_match(_item_label(i)) for i in new.get(key) or []}
        missing = [_item_label(i) for i in old.get(key) or []
                   if _item_label(i) and normalize_for_match(_item_label(i)) not in new_labels]
        if missing:
            out[key] = missing
    return out or None


def _conflict_count(conflicts: dict) -> int:
    return sum(len(conflicts.get(k) or []) for k in ("skills", "experience", "education"))


def _clean_profile(data: dict) -> dict:
    def strs(v):
        return [str(x).strip() for x in (v or []) if str(x).strip()][:100]

    def items(v, keys):
        out = []
        for x in (v or [])[:50]:
            if isinstance(x, dict):
                # Other fields the AI extracted (bullets, kind, ...) are kept as they were.
                row = {**x, **{k: str(x.get(k) or "").strip()[:300] for k in keys}}
                if any(row[k] for k in keys):
                    out.append(row)
        return out

    return {"summary": str(data.get("summary") or "").strip()[:3000],
            "skills": strs(data.get("skills")),
            "experience": items(data.get("experience"), ("title", "organization", "period")),
            "education": items(data.get("education"), ("degree", "institution", "period")),
            "projects": items(data.get("projects"), ("name",))}


def edit_profile(db: Session, pc_id: int, structured: dict, note: str, role: Role) -> CandidateProfileVersion:
    """HR corrects data the AI extracted wrongly. Creates a new profile version (created_by=hr, with the
    reason); older versions stay. Evaluations based on the old data are kept and marked stale."""
    pc = get_candidate(db, pc_id)
    prev = latest_profile(db, pc_id)
    if prev is None:
        raise AppError("no_profile", "Hồ sơ chưa được chuẩn hóa; chưa có gì để sửa.", 409)
    if not (note or "").strip():
        raise AppError("note_required", "Hãy ghi lý do sửa để lưu lịch sử.", 400)
    data = _clean_profile(structured)
    # Fields HR did not send (other keys the AI extracted) are kept from the previous version.
    merged = {**(prev.structured or {}), **data}
    if merged == (prev.structured or {}):
        raise AppError("no_change", "Không có thay đổi nào so với phiên bản hiện tại.", 400)
    pv = CandidateProfileVersion(pool_candidate_id=pc_id, version=prev.version + 1, source_version_id=prev.source_version_id,
                                 structured=merged, created_by="hr", note=note.strip()[:1000])
    db.add(pv)
    pc.profile = {**(pc.profile or {}), "structured": merged, "source_version_id": prev.source_version_id}
    n = 0
    for m in db.execute(select(CandidateJobMatch).where(CandidateJobMatch.pool_candidate_id == pc_id,
                                                        CandidateJobMatch.status == "evaluated")).scalars():
        m.status = "stale"
        n += 1
    for e in db.execute(select(Candidate).where(Candidate.pool_candidate_id == pc_id)).scalars():
        e.stale = True
    changed = [k for k in PROFILE_KEYS if (prev.structured or {}).get(k) != merged.get(k)]
    log_action(db, role.value, "profile_edited", None, "pool_candidate", str(pc_id),
               f"HR sửa hồ sơ {code(pc_id)} (phiên bản {pv.version}; {', '.join(changed)}): {note.strip()[:200]}"
               + (f". {n} kết quả cũ chuyển sang cần đánh giá lại." if n else ""))
    db.flush()
    orchestrator.emit(db, "candidate_profile_updated", "pool_candidate", pc_id, {"profile_version": pv.version},
                      key=f"candidate_profile_updated:{pc_id}:{pv.version}")
    db.commit()
    return pv


def review_conflicts(db: Session, pc_id: int, role: Role) -> None:
    pv = latest_profile(db, pc_id)
    if pv is None or not pv.conflicts or pv.conflicts.get("reviewed_at"):
        raise AppError("no_conflicts", "Không có thông tin mâu thuẫn nào chờ xem.", 409)
    pv.conflicts = {**pv.conflicts, "reviewed_by": role.value, "reviewed_at": _now().isoformat()}
    log_action(db, role.value, "profile_conflicts_reviewed", None, "pool_candidate", str(pc_id),
               f"HR đã xem thông tin mâu thuẫn của {code(pc_id)} (phiên bản hồ sơ {pv.version}).")
    db.commit()


@orchestrator.handler("permission_granted")
def on_permission_granted(db: Session, ev, c) -> dict:
    pc_id = int(ev.entity_id)
    pc = db.get(PoolCandidate, pc_id)
    if pc is None:
        return {"status": "gone"}
    if pc.status == "needs_review":
        return {"status": "waiting_identity_review"}
    ver = latest_version(db, pc_id)
    if ver is not None and ver.status in ("uploaded",):
        return {"status": "waiting_parse"}  # cv_uploaded will continue once the file is read
    if ver is not None and ver.status in ("pending_permission", "queued"):
        ver.status = "queued"
        db.commit()
    return analyze(db, pc_id, c, ev.id)


@orchestrator.handler("permission_revoked")
def on_permission_revoked(db: Session, ev, c) -> dict:
    """Stop using the CV: open matches are stopped, nothing new is matched (BR06, BR23)."""
    pc_id = int(ev.entity_id)
    n = 0
    for m in db.execute(select(CandidateJobMatch).where(CandidateJobMatch.pool_candidate_id == pc_id)).scalars():
        if m.status not in ("evaluated", "not_matched", "stale"):
            m.status, m.error = "stale", "Quyền xử lý dữ liệu không còn hiệu lực."
            n += 1
    for v in db.execute(select(CandidateDocumentVersion)
                        .join(CandidateDocumentRecord, CandidateDocumentRecord.id == CandidateDocumentVersion.document_id)
                        .where(CandidateDocumentRecord.pool_candidate_id == pc_id,
                               CandidateDocumentVersion.status.in_(("queued", "pending_permission", "completed")))).scalars():
        v.status = "restricted"
    db.commit()
    return {"stopped_matches": n}


def resolve_identity_match(db: Session, match_id: int, same_person: bool, role: Role) -> CandidateIdentityMatch:
    im = db.get(CandidateIdentityMatch, match_id)
    if im is None or im.status != "pending":
        raise AppError("identity_match_not_pending", "Trường hợp nghi trùng này đã được xử lý.", 409)
    im.resolved_by, im.resolved_at = role.value, _now()
    new_pc = db.get(PoolCandidate, im.new_candidate_id)
    if same_person:
        im.status = "merged"
        keep = im.existing_candidate_id
        log_action(db, role.value, "identity_merged", None, "pool_candidate", str(keep),
                   f"HR xác minh {code(im.new_candidate_id)} và {code(keep)} là cùng một người; CV mới thành phiên bản mới.")
        db.flush()
        _move_document(db, new_pc, keep)
        pc_id = keep
    else:
        im.status = "rejected"
        new_pc.status = "active"
        pc_id = new_pc.id
        log_action(db, role.value, "identity_rejected", None, "pool_candidate", str(pc_id),
                   f"HR xác minh {code(pc_id)} và {code(im.existing_candidate_id)} là hai người khác nhau.")
    db.commit()
    ver = latest_version(db, pc_id)
    if ver is not None and ver.status == "needs_review":
        ver.status = "uploaded"
    db.commit()
    if permission_state(current_permission(db, pc_id)) == "granted":
        orchestrator.emit(db, "permission_granted", "pool_candidate", pc_id, {"after": "identity_review"},
                          key=f"permission_granted:identity:{im.id}")
    else:
        if ver is not None:
            ver.status = "pending_permission"
        db.commit()
    return im


# ---------------------------------------------------------------- read
def get_candidate(db: Session, pc_id: int) -> PoolCandidate:
    pc = db.get(PoolCandidate, pc_id)
    if pc is None:
        raise AppError("candidate_not_found", "Không tìm thấy ứng viên trong kho.", 404)
    return pc


def _contact_status(db: Session, pc_id: int, job_id: int | None = None) -> dict | None:
    stmt = select(CandidateContact).where(CandidateContact.pool_candidate_id == pc_id)
    if job_id is not None:
        stmt = stmt.where((CandidateContact.job_id == job_id) | (CandidateContact.job_id.is_(None)))
    c = db.execute(stmt.order_by(CandidateContact.id.desc()).limit(1)).scalar_one_or_none()
    return {"status": c.status, "at": c.created_at} if c else None


def summary(db: Session, pc: PoolCandidate, ident: PoolIdentity | None, role: Role) -> dict:
    perm = current_permission(db, pc.id)
    ver = latest_version(db, pc.id)
    skills = ((pc.profile or {}).get("structured") or {}).get("skills", [])
    n_matches = db.execute(select(func.count()).select_from(CandidateJobMatch).where(
        CandidateJobMatch.pool_candidate_id == pc.id, CandidateJobMatch.status.notin_(("not_matched",)))).scalar() or 0
    return {
        "id": pc.id, "code": code(pc.id), "status": pc.status, "status_label": CANDIDATE_STATUS_VI.get(pc.status, pc.status),
        "full_name": ident.full_name if ident else None,
        "email": ident.email if ident and role == Role.hr else None,
        "phone": ident.phone if ident and role == Role.hr else None,
        "permission": permission_state(perm), "permission_label": PERMISSION_VI[permission_state(perm)],
        "permission_scope": perm.scope if perm and permission_state(perm) == "granted" else None,
        "cv_status": ver.status if ver else None, "cv_status_label": VERSION_STATUS_VI.get(ver.status, ver.status) if ver else None,
        "skills": skills[:8], "match_count": n_matches, "contact": _contact_status(db, pc.id),
        "created_at": pc.created_at, "updated_at": pc.updated_at,
    }


def _matches_text(values, needle: str) -> bool:
    return needle in normalize_for_match(" ".join(values))


def list_candidates(db: Session, role: Role, status: str | None = None, permission: str | None = None,
                    q: str | None = None, skill: str | None = None, experience: str | None = None,
                    education: str | None = None) -> list[dict]:
    rows = db.execute(select(PoolCandidate, PoolIdentity).outerjoin(PoolIdentity, PoolIdentity.pool_candidate_id == PoolCandidate.id)
                      .order_by(PoolCandidate.id.desc())).all()
    out = []
    needle = normalize_for_match(q or "").strip()
    filters = {k: normalize_for_match(v or "").strip() for k, v in
               (("skills", skill), ("experience", experience), ("education", education))}
    for pc, ident in rows:
        structured = (pc.profile or {}).get("structured") or {}
        if any(f and not _matches_text([_item_label(i) for i in structured.get(k) or []], f) for k, f in filters.items()):
            continue
        s = summary(db, pc, ident, role)
        if status and s["status"] != status:
            continue
        if permission and s["permission"] != permission:
            continue
        if needle:
            hay = normalize_for_match(" ".join([s["code"], s["full_name"] or "", " ".join(s["skills"]),
                                               " ".join(((pc.profile or {}).get("structured") or {}).get("skills", []))]))
            if needle not in hay:
                continue
        out.append(s)
    return out


def detail(db: Session, pc_id: int, role: Role) -> dict:
    pc = get_candidate(db, pc_id)
    ident = db.get(PoolIdentity, pc_id)
    out = summary(db, pc, ident, role)
    versions = db.execute(select(CandidateDocumentVersion, CandidateDocumentRecord)
                          .join(CandidateDocumentRecord, CandidateDocumentRecord.id == CandidateDocumentVersion.document_id)
                          .where(CandidateDocumentRecord.pool_candidate_id == pc_id)
                          .order_by(CandidateDocumentVersion.created_at.desc(), CandidateDocumentVersion.id.desc())).all()
    out["cv_versions"] = [{"id": v.id, "version": v.version, "status": v.status, "status_label": VERSION_STATUS_VI.get(v.status, v.status),
                           "original_filename": v.original_filename if role == Role.hr else None, "source": d.source,
                           "file_type": v.file_type, "injection_suspected": v.injection_suspected,
                           "parse_warnings": v.parse_warnings, "error": v.error, "created_at": v.created_at}
                          for v, d in versions]
    profiles = db.execute(select(CandidateProfileVersion).where(CandidateProfileVersion.pool_candidate_id == pc_id)
                          .order_by(CandidateProfileVersion.version.desc())).scalars().all()
    out["profile_versions"] = [{"id": p.id, "version": p.version, "source_version_id": p.source_version_id,
                                "structured": p.structured, "created_by": p.created_by, "note": p.note,
                                "conflicts": p.conflicts, "created_at": p.created_at}
                               for p in profiles]
    perms = db.execute(select(CandidatePermission).where(CandidatePermission.pool_candidate_id == pc_id)
                       .order_by(CandidatePermission.id.desc())).scalars().all()
    out["permissions"] = [{"id": p.id, "status": p.status, "status_label": PERMISSION_VI.get(p.status, p.status),
                           "scope": p.scope, "scope_label": SCOPE_VI.get(p.scope) if p.scope else None, "method": p.method,
                           "evidence": p.evidence, "granted_at": p.granted_at, "expires_at": p.expires_at,
                           "recorded_by": p.recorded_by, "created_at": p.created_at} for p in perms]
    ims = db.execute(select(CandidateIdentityMatch).where(
        ((CandidateIdentityMatch.new_candidate_id == pc_id) | (CandidateIdentityMatch.existing_candidate_id == pc_id)))
        .order_by(CandidateIdentityMatch.id.desc())).scalars().all()
    out["identity_matches"] = [_identity_match(db, im, role) for im in ims]
    from app.services import matching
    out["matches"] = [matching.serialize(db, m, role) for m in db.execute(
        select(CandidateJobMatch).where(CandidateJobMatch.pool_candidate_id == pc_id)
        .order_by(CandidateJobMatch.updated_at.desc())).scalars()]
    contacts = db.execute(select(CandidateContact).where(CandidateContact.pool_candidate_id == pc_id)
                          .order_by(CandidateContact.id.desc())).scalars().all()
    from app.services import hr_actions
    out["contacts"] = [hr_actions.serialize_contact(db, c) for c in contacts]
    fb = db.execute(select(HRFeedback).join(Candidate, Candidate.id == HRFeedback.evaluation_id)
                    .where(Candidate.pool_candidate_id == pc_id).order_by(HRFeedback.id.desc())).scalars().all()
    out["feedback"] = [hr_actions.serialize_feedback(f, db) for f in fb]
    return out


def _identity_match(db: Session, im: CandidateIdentityMatch, role: Role) -> dict:
    a, b = db.get(PoolIdentity, im.new_candidate_id), db.get(PoolIdentity, im.existing_candidate_id)
    return {"id": im.id, "status": im.status, "signals": im.signals,
            "new": {"id": im.new_candidate_id, "code": code(im.new_candidate_id), "full_name": a.full_name if a else None},
            "existing": {"id": im.existing_candidate_id, "code": code(im.existing_candidate_id),
                         "full_name": b.full_name if b else None},
            "resolved_by": im.resolved_by, "resolved_at": im.resolved_at, "created_at": im.created_at}


def pending_identity_matches(db: Session, role: Role) -> list[dict]:
    return [_identity_match(db, im, role) for im in db.execute(
        select(CandidateIdentityMatch).where(CandidateIdentityMatch.status == "pending")
        .order_by(CandidateIdentityMatch.id)).scalars()]


def pool_stats(db: Session) -> dict:
    by_status: dict[str, int] = {}
    by_permission: dict[str, int] = {}
    for pc in db.execute(select(PoolCandidate)).scalars():
        by_status[pc.status] = by_status.get(pc.status, 0) + 1
        st = permission_state(current_permission(db, pc.id))
        by_permission[st] = by_permission.get(st, 0) + 1
    scored = db.execute(select(func.count()).select_from(CandidateScoreRecord)).scalar() or 0
    return {"by_status": by_status, "by_permission": by_permission, "total": sum(by_status.values()), "evaluations": scored}
