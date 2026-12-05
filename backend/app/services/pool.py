"""Candidate Pool (process B): CV upload, identity resolution, CV versions and normalized profiles
(Candidate Intelligence Agent), plus restricting / archiving a candidate.

RE:CRUIT is an internal recruiting tool: HR uploads CVs received in a valid recruiting process and the system
processes them under company data policy; there is no per-CV permission workflow. Rules kept here: a name
alone never merges two people (BR09); a new CV is a new version (BR10); the profile keeps its source version
and time (BR11); a restricted or archived candidate is never matched, evaluated or contacted. Only redacted
text ever reaches the LLM.
"""

import hashlib
import io
import re
import uuid
import zipfile
from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import Text, cast, func, or_, select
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
    CandidateProfileVersion,
    CandidateScoreRecord,
    CVFileBlob,
    HRFeedback,
    PoolCandidate,
    PoolIdentity,
)
from app.schemas.common import ParseStatus
from app.schemas.cv import CVSegment
from app.services import orchestrator
from app.services.agent_log import log_action
from app.services.normalization import normalize_for_match

MAX_FILES = 20
CANDIDATE_STATUS_VI = {"incomplete": "Chưa đủ dữ liệu", "active": "Hoạt động", "needs_review": "Cần HR xác minh",
                       "restricted": "Hạn chế xử lý", "archived": "Lưu trữ"}
INACTIVE = ("restricted", "archived")  # never matched, evaluated or contacted
# Per-CV progress. "completed" only means the profile is ready: the CV belongs to no position until HR selects it.
VERSION_STATUS_VI = {"uploaded": "Đã tiếp nhận", "extracting": "Đang trích xuất nội dung", "queued": "Chờ chuẩn hóa",
                     "processing": "Đang chuẩn hóa hồ sơ", "completed": "Hồ sơ sẵn sàng", "needs_review": "Cần HR xác minh",
                     "failed": "Xử lý thất bại", "restricted": "Hạn chế", "deleted": "Đã xóa"}


def code(pc_id: int) -> str:
    return f"UV-{pc_id:04d}"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def is_inactive(pc: PoolCandidate | None) -> bool:
    return pc is None or pc.status in INACTIVE


def ensure_active(pc: PoolCandidate, what: str) -> None:
    if pc.status in INACTIVE:
        raise AppError("candidate_restricted", f"Hồ sơ đang {CANDIDATE_STATUS_VI[pc.status].lower()}; không {what}.", 409)


STATUS_ACTIONS = {"restrict": "restricted", "archive": "archived", "reactivate": None}


def change_status(db: Session, pc_id: int, action: str, reason: str | None, role: Role) -> PoolCandidate:
    """Restrict (valid request or company policy), archive, or make active again. Restricting / archiving
    stops matches still waiting; results already produced are kept for audit."""
    pc = get_candidate(db, pc_id)
    if action not in STATUS_ACTIONS:
        raise AppError("invalid_action", "Thao tác không hợp lệ.", 400)
    reason = (reason or "").strip()
    if action != "reactivate" and len(reason) < 3:
        raise AppError("reason_required", "Hãy ghi lý do hạn chế hoặc lưu trữ hồ sơ.", 400)
    before = pc.status
    if action == "reactivate":
        if pc.status not in INACTIVE:
            raise AppError("not_inactive", "Hồ sơ đang hoạt động.", 409)
        pending = db.execute(select(func.count()).select_from(CandidateIdentityMatch).where(
            CandidateIdentityMatch.new_candidate_id == pc_id, CandidateIdentityMatch.status == "pending")).scalar()
        pc.status = "needs_review" if pending else ("active" if pc.profile else "incomplete")
        pc.restricted_at, pc.restricted_reason = None, None
    else:
        pc.status = STATUS_ACTIONS[action]
        pc.restricted_at, pc.restricted_reason = _now(), reason[:1000]
        n = 0
        for m in db.execute(select(CandidateJobMatch).where(CandidateJobMatch.pool_candidate_id == pc_id)).scalars():
            if m.status not in ("evaluated", "not_matched", "stale"):
                m.status, m.error = "stale", f"Hồ sơ bị {CANDIDATE_STATUS_VI[pc.status].lower()}."
                n += 1
    log_action(db, role.value, f"candidate_{action}", None, "pool_candidate", str(pc_id),
               f"{code(pc_id)}: {CANDIDATE_STATUS_VI.get(before, before)} → {CANDIDATE_STATUS_VI[pc.status]}"
               + (f". Lý do: {reason[:300]}" if reason else ""))
    orchestrator.emit(db, "candidate_status_changed", "pool_candidate", pc_id, {"from": before, "to": pc.status})
    return pc


# ---------------------------------------------------------------- upload
def upload(db: Session, files: list[tuple[str, bytes]], role: Role, source: str | None) -> list[dict]:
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
                                       file_type=ext, original_filename=name[:300], status="uploaded",
                                       uploaded_by=role.value)
        db.add(ver)
        db.flush()
        db.add(CVFileBlob(version_id=ver.id, data=data))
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
    for model in (Candidate, CandidateContact, CandidateJobMatch, CandidateProfileVersion):
        for row in db.execute(select(model).where(model.pool_candidate_id == src_pc.id)).scalars():
            row.pool_candidate_id = dst_pc_id
    db.flush()
    db.delete(src_pc)
    db.flush()


def cv_file(db: Session, ver: CandidateDocumentVersion) -> Path:
    """Path of the original CV file. The disk copy is a cache: when the host lost it (restart without a
    persistent disk) it is written again from the copy kept in the database."""
    path = Path(ver.file_path) if ver.file_path else None
    if path is not None and path.exists():
        return path
    blob = db.get(CVFileBlob, ver.id)
    if blob is None:
        raise AppError("cv_file_missing", "Máy chủ không còn file CV của phiên bản này; hãy tải lại CV.", 409)
    if path is None:
        path = Path(get_settings().upload_dir) / "pool" / "restored" / f"{ver.id}_{ver.file_sha256[:12]}.{ver.file_type}"
        ver.file_path = str(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(blob.data)
    return path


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
    ver.status, ver.error = "extracting", None
    db.commit()
    try:
        return _read_cv(db, ev, ver, pc_id, c)
    except Exception as exc:
        db.rollback()
        ver = db.get(CandidateDocumentVersion, int(ev.entity_id))
        ver.status, ver.error = "failed", (getattr(exc, "message", None) or str(exc) or "Lỗi khi đọc CV.")[:500]
        db.commit()
        raise


def _read_cv(db: Session, ev, ver: CandidateDocumentVersion, pc_id: int, c) -> dict:
    with orchestrator.agent_run(db, "candidate_intelligence", ev.id, f"cv_version:{ver.id}") as run:
        outcome = process_cv(None, ver.original_filename or ver.file_path, cv_file(db, ver).read_bytes())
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


PII_REVIEWED = "pii_reviewed_by_hr"
PII_REVIEW_MSG = ("Chưa chắc đã ẩn hết thông tin cá nhân (không tìm thấy nhãn họ tên rõ ràng). AI chưa đọc CV này. "
                  "HR xem bản đã ẩn danh, ẩn thêm nếu còn sót, rồi xác nhận để tiếp tục xử lý.")


def pii_review_pending(ver: CandidateDocumentVersion | None) -> bool:
    """The PII redaction of this CV version was uncertain and HR has not checked it yet: nothing of it may go
    to the LLM (no structuring, embedding, matching or evaluation)."""
    w = (ver.parse_warnings or []) if ver is not None else []
    return "pii_redaction_uncertain" in w and PII_REVIEWED not in w


def _after_identity(db: Session, pc_id: int, c) -> dict:
    pc = db.get(PoolCandidate, pc_id)
    ver = latest_version(db, pc_id)
    if pii_review_pending(ver):
        ver.status, ver.error = "needs_review", PII_REVIEW_MSG
        log_action(db, "candidate_intelligence", "pii_review_needed", None, "pool_candidate", str(pc_id),
                   f"{code(pc_id)}: chưa chắc đã ẩn hết thông tin cá nhân; dừng trước khi gọi AI, chờ HR kiểm tra.")
        db.commit()
        return {"status": "pii_review", "pool_candidate_id": pc_id}
    if is_inactive(pc):
        if ver is not None and ver.status != "failed":
            ver.status = "restricted"
        db.commit()
        return {"status": "restricted", "pool_candidate_id": pc_id}
    if ver is not None:
        ver.status = "queued"
    db.commit()
    return analyze(db, pc_id, c)


def analyze(db: Session, pc_id: int, c, event_id: int | None = None) -> dict:
    """Candidate Intelligence, step 2: normalize the latest CV with the LLM (redacted text),
    store a profile version with its source, embed it, then hand over to matching."""
    ver = latest_version(db, pc_id)
    if ver is None:
        return {"status": "no_cv"}
    if pii_review_pending(ver):  # never send text whose redaction is uncertain to the LLM
        return {"status": "pii_review"}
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
            # The embedding belongs to this CV version only. If it failed, matching falls back to keywords:
            # the previous CV's embedding is never used for the new CV.
            pc.embedding = embedding
            pc.profile["embedding_version_id"] = ver.id if embedding is not None else None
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

    # Only the fields HR actually sent are taken: a field left out keeps its previous value, a field sent
    # empty is cleared on purpose.
    out: dict = {}
    if "summary" in data:
        out["summary"] = str(data.get("summary") or "").strip()[:3000]
    if "skills" in data:
        out["skills"] = strs(data.get("skills"))
    for key, keys in (("experience", ("title", "organization", "period")), ("education", ("degree", "institution", "period")),
                      ("projects", ("name",))):
        if key in data:
            out[key] = items(data.get(key), keys)
    return out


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
    if not data:
        raise AppError("no_change", "Không có trường nào được gửi để sửa.", 400)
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


@orchestrator.handler("cv_processing_requested")
def on_processing_requested(db: Session, ev, c) -> dict:
    """Continue a CV that waits (after HR verified a possible duplicate, or HR pressed "process")."""
    pc_id = int(ev.entity_id)
    pc = db.get(PoolCandidate, pc_id)
    if pc is None:
        return {"status": "gone"}
    if pc.status == "needs_review":
        return {"status": "waiting_identity_review"}
    ver = latest_version(db, pc_id)
    if ver is not None and ver.status in ("uploaded", "extracting"):
        return {"status": "waiting_parse"}  # cv_uploaded continues once the file is read
    return _after_identity(db, pc_id, c)


def redacted_text(db: Session, pc_id: int, version_id: int) -> dict:
    """The redacted text of one CV version, for HR to check the PII separation."""
    ver = db.get(CandidateDocumentVersion, version_id)
    if ver is None or candidate_of_version(db, version_id) != pc_id:
        raise AppError("cv_version_not_found", "Không tìm thấy phiên bản CV.", 404)
    return {"version_id": ver.id, "version": ver.version, "pending": pii_review_pending(ver),
            "warnings": ver.parse_warnings or [],
            "segments": [{"segment_id": s["segment_id"], "text": s["text"]} for s in (ver.redacted_segments or [])]}


def confirm_pii_review(db: Session, pc_id: int, version_id: int, extra_terms: list[str], role: Role) -> dict:
    """HR checked the redacted text: hides any extra words HR lists (names, addresses...), then lets the CV go on
    to the AI. The original file is kept; the warning stays in the history."""
    from app.services.pii import _accent_class

    ver = db.get(CandidateDocumentVersion, version_id)
    if ver is None or candidate_of_version(db, version_id) != pc_id:
        raise AppError("cv_version_not_found", "Không tìm thấy phiên bản CV.", 404)
    if not pii_review_pending(ver):
        raise AppError("pii_review_not_needed", "Phiên bản CV này không chờ kiểm tra ẩn danh.", 409)
    ensure_active(get_candidate(db, pc_id), "xử lý CV")
    terms = sorted({t.strip() for t in extra_terms if t and len(t.strip()) >= 2}, key=len, reverse=True)
    hidden = 0
    if terms:
        pattern = re.compile("|".join("".join(_accent_class(ch) for ch in t) for t in terms), re.I)
        segs = []
        for s in ver.redacted_segments or []:
            new, n = pattern.subn("[PII]", s["text"])
            hidden += n
            segs.append({**s, "text": new})
        ver.redacted_segments = segs
    ver.parse_warnings = [*(ver.parse_warnings or []), PII_REVIEWED]
    ver.status, ver.error = "queued", None
    log_action(db, role.value, "pii_review_confirmed", None, "pool_candidate", str(pc_id),
               f"HR kiểm tra ẩn danh CV phiên bản {ver.version} của {code(pc_id)}"
               + (f", ẩn thêm {hidden} chỗ ({len(terms)} từ)." if terms else ", không cần ẩn thêm."))
    db.commit()
    orchestrator.emit(db, "cv_processing_requested", "pool_candidate", pc_id, {"role": role.value, "pii_review": True})
    return {"hidden": hidden, "status": ver.status}


def request_processing(db: Session, pc_id: int, role: Role) -> None:
    pc = get_candidate(db, pc_id)
    ensure_active(pc, "xử lý CV")
    log_action(db, role.value, "cv_processing_requested", None, "pool_candidate", str(pc_id),
               f"HR yêu cầu xử lý CV của {code(pc_id)}")
    orchestrator.emit(db, "cv_processing_requested", "pool_candidate", pc_id, {"role": role.value})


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
    orchestrator.emit(db, "cv_processing_requested", "pool_candidate", pc_id, {"after": "identity_review"},
                      key=f"cv_processing_requested:identity:{im.id}")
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
    ver = latest_version(db, pc.id)
    skills = ((pc.profile or {}).get("structured") or {}).get("skills", [])
    n_matches = db.execute(select(func.count()).select_from(CandidateJobMatch).where(
        CandidateJobMatch.pool_candidate_id == pc.id, CandidateJobMatch.status.notin_(("not_matched", "removed")))).scalar() or 0
    return {
        "id": pc.id, "code": code(pc.id), "status": pc.status, "status_label": CANDIDATE_STATUS_VI.get(pc.status, pc.status),
        "full_name": ident.full_name if ident else None,
        "email": ident.email if ident and role == Role.hr else None,
        "phone": ident.phone if ident and role == Role.hr else None,
        "restricted_at": pc.restricted_at, "restricted_reason": pc.restricted_reason,
        "cv_status": ver.status if ver else None, "cv_status_label": VERSION_STATUS_VI.get(ver.status, ver.status) if ver else None,
        "skills": skills[:8], "match_count": n_matches, "contact": _contact_status(db, pc.id),
        "created_at": pc.created_at, "updated_at": pc.updated_at,
    }


def _json_like(path: list[str], needle: str):
    col = PoolCandidate.profile["structured"]
    for k in path:
        col = col[k]
    return func.lower(cast(col, Text)).like(f"%{needle.lower()}%")


def list_candidates(db: Session, role: Role, status: str | None = None, q: str | None = None,
                    skill: str | None = None, experience: str | None = None, education: str | None = None,
                    page: int = 1, page_size: int = 20, cv_status: str | None = None) -> tuple[list[dict], int]:
    """Filter, count and page in PostgreSQL; only the page's rows are serialized."""
    stmt = select(PoolCandidate, PoolIdentity).outerjoin(PoolIdentity, PoolIdentity.pool_candidate_id == PoolCandidate.id)
    if status:
        stmt = stmt.where(PoolCandidate.status == status)
    if cv_status:
        stmt = stmt.where(select(CandidateDocumentVersion.id)
                          .join(CandidateDocumentRecord, CandidateDocumentRecord.id == CandidateDocumentVersion.document_id)
                          .where(CandidateDocumentRecord.pool_candidate_id == PoolCandidate.id,
                                 CandidateDocumentVersion.status == cv_status).exists())
    if (q or "").strip():
        needle = q.strip().lower()
        m = re.fullmatch(r"(?:uv-?)?0*(\d+)", needle)
        conds = [func.lower(PoolIdentity.full_name).like(f"%{needle}%"), _json_like(["skills"], needle)]
        if m:
            conds.append(PoolCandidate.id == int(m.group(1)))
        stmt = stmt.where(or_(*conds))
    for path, val in ((["skills"], skill), (["experience"], experience), (["education"], education)):
        if (val or "").strip():
            stmt = stmt.where(_json_like(path, val.strip()))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar() or 0
    rows = db.execute(stmt.order_by(PoolCandidate.updated_at.desc(), PoolCandidate.id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    return [summary(db, pc, ident, role) for pc, ident in rows], total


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
                           "file_type": v.file_type, "uploaded_by": v.uploaded_by, "injection_suspected": v.injection_suspected,
                           "parse_warnings": v.parse_warnings, "error": v.error, "created_at": v.created_at}
                          for v, d in versions]
    profiles = db.execute(select(CandidateProfileVersion).where(CandidateProfileVersion.pool_candidate_id == pc_id)
                          .order_by(CandidateProfileVersion.version.desc())).scalars().all()
    out["profile_versions"] = [{"id": p.id, "version": p.version, "source_version_id": p.source_version_id,
                                "structured": p.structured, "created_by": p.created_by, "note": p.note,
                                "conflicts": p.conflicts, "created_at": p.created_at}
                               for p in profiles]
    from app.db.models import AgentAction
    from app.services.agent_log import serialize as serialize_action
    out["history"] = [serialize_action(a) for a in db.execute(
        select(AgentAction).where(AgentAction.entity_type == "pool_candidate", AgentAction.entity_id == str(pc_id))
        .order_by(AgentAction.id.desc()).limit(100)).scalars()]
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
    by_status = dict(db.execute(select(PoolCandidate.status, func.count()).group_by(PoolCandidate.status)).all())
    cv = dict(db.execute(select(CandidateDocumentVersion.status, func.count()).group_by(CandidateDocumentVersion.status)).all())
    scored = db.execute(select(func.count()).select_from(CandidateScoreRecord)).scalar() or 0
    return {"by_status": by_status, "cv_by_status": cv, "total": sum(by_status.values()), "evaluations": scored}


def edit_identity(db: Session, pc_id: int, data: dict, role: Role) -> None:
    """HR corrects the name / email / phone of a person (PII, HR only, never sent to the LLM).
    Only the fields that were sent change. The log keeps which fields changed, not their values."""

    pc = get_candidate(db, pc_id)
    ident = db.get(PoolIdentity, pc_id)
    if ident is None:
        ident = PoolIdentity(pool_candidate_id=pc_id)
        db.add(ident)
    changed = []
    for key, limit in (("full_name", 200), ("email", 200), ("phone", 50)):
        if key not in data:
            continue
        value = (data[key] or "").strip()[:limit] or None
        if key == "email" and value and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", value):
            raise AppError("invalid_email", "Email chưa đúng định dạng.", 400)
        if getattr(ident, key) != value:
            setattr(ident, key, value)
            changed.append({"full_name": "họ tên", "email": "email", "phone": "số điện thoại"}[key])
    if changed:
        log_action(db, role.value, "identity_updated", None, "pool_candidate", str(pc.id),
                   f"{code(pc.id)}: HR sửa {', '.join(changed)}")
    db.commit()
