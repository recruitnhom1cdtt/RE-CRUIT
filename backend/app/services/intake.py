"""Intake agent: CVs that arrive without a position (general applications, referrals, job fairs, old
applicants) go into one inbox; the agent decides what to do with each CV.

For every CV the agent:
1. reads it and redacts PII by rules (Agent 2) - only redacted text is embedded or sent to the LLM;
2. skips CVs already received (same file) instead of screening them twice;
3. ranks the open positions (jobs with a locked rubric) by similarity, then asks the LLM which of the top
   positions fit (zero, one or several), with verified quotes (services/routing.py);
4. applies a written policy (not the model) to choose the next step:
   - good fit with verified evidence -> screens the CV for that position on its own (at most 2 positions),
     using the normal screening workflow and the locked rubric (act, then report);
   - partial fit, suspected prompt injection, or AI unavailable -> waits for HR (needs_review);
   - no fitting position -> talent pool (kho ứng viên); when a new position is locked later, the
     rediscovery step suggests matching pool CVs to HR (a recruiter contacts an old applicant first, so
     rediscovered CVs are never screened without HR);
   - autonomy "suggest" -> never screens on its own, every proposal waits for HR.
Every decision is logged with its reason (agent_actions). Screening, scoring, and hiring decisions stay
exactly as before: Python scores against the locked rubric, humans decide.
"""

import hashlib
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents.nodes.cv_parsing import process_cv
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.roles import Role
from app.db.models import Candidate, CandidateScoreRecord, InboxItem, ScreeningRun
from app.db.session import SessionLocal
from app.schemas.common import ParseStatus
from app.schemas.cv import CVSegment
from app.services import routing, runs
from app.services.agent_log import log_action
from app.services.llm import LLMError, StructuredLLM

MAX_FILES = 20
DEFAULT = object()  # "load the configured embedder"; None means "no embedder" (keyword similarity)
STATUS_VI = {"processing": "Đang xử lý", "screened": "Đã sàng lọc", "needs_review": "Cần HR xem",
             "talent_pool": "Kho ứng viên", "duplicate": "Trùng CV", "failed": "Không đọc được", "dismissed": "Đã bỏ qua"}


# ---------------------------------------------------------------- intake
def create_batch(db: Session, files: list[tuple[str, bytes]], autonomy: str, role: Role) -> tuple[str, list[int]]:
    settings = get_settings()
    if not files:
        raise AppError("no_files", "Chưa chọn CV nào.", 400)
    if len(files) > MAX_FILES:
        raise AppError("too_many_files", f"Tối đa {MAX_FILES} CV mỗi lần tải.", 400)
    if autonomy not in ("auto", "suggest"):
        raise AppError("invalid_autonomy", "Chế độ không hợp lệ.", 400)
    batch = uuid.uuid4().hex[:10]
    folder = Path(settings.upload_dir) / "inbox" / batch
    folder.mkdir(parents=True, exist_ok=True)
    ids = []
    for i, (name, data) in enumerate(files, start=1):
        if len(data) > settings.max_upload_mb * 1024 * 1024:
            raise AppError("file_too_large", f"File {name} vượt quá {settings.max_upload_mb} MB.", 400)
        sha = hashlib.sha256(data).hexdigest()
        ext = Path(name).suffix.lower().lstrip(".") or "bin"
        path = folder / f"{i:02d}_{sha[:12]}.{ext}"
        path.write_bytes(data)
        item = InboxItem(batch_id=batch, file_path=str(path), file_sha256=sha, file_type=ext,
                         original_filename=name[:300], status="processing", autonomy=autonomy)
        db.add(item)
        db.flush()
        ids.append(item.id)
    log_action(db, role.value, "cv_batch_uploaded", None, "inbox_batch", batch,
               f"Tải {len(files)} CV vào hộp CV chung (chế độ: {'tự sàng lọc' if autonomy == 'auto' else 'chỉ gợi ý'})")
    db.commit()
    return batch, ids


def _already_screened(db: Session, sha: str, job_id: int) -> int | None:
    """Run id where this exact file was already scored for this position, if any."""
    return db.execute(
        select(ScreeningRun.id).join(Candidate, Candidate.run_id == ScreeningRun.id)
        .join(CandidateScoreRecord, (CandidateScoreRecord.run_id == Candidate.run_id)
              & (CandidateScoreRecord.candidate_id == Candidate.id))
        .where(ScreeningRun.job_id == job_id, Candidate.file_sha256 == sha).limit(1)
    ).scalar_one_or_none()


def decide_next_step(item_autonomy: str, injection: bool, decision: dict | None, llm_error: str | None) -> dict:
    """The intake policy. Pure function so it can be tested and read: returns status, reason, targets."""
    if llm_error:
        return {"status": "needs_review", "reason": f"Chưa gọi được AI để chọn vị trí ({llm_error}). "
                "Xem mức giống nhau với từng vị trí và chọn giúp.", "targets": []}
    matches = (decision or {}).get("matches", [])
    good = [m for m in matches if m["fit"] == "good"][: routing.MAX_MATCHES]
    if injection:
        return {"status": "needs_review", "reason": "CV có dấu hiệu chứa câu lệnh gửi cho AI; cần HR xem trước khi sàng lọc.",
                "targets": []}
    if not matches:
        return {"status": "talent_pool", "reason": "Chưa có vị trí đang mở phù hợp; lưu vào kho ứng viên.", "targets": []}
    if not good:
        names = ", ".join(m["title"] for m in matches)
        return {"status": "needs_review", "reason": f"Chỉ phù hợp một phần với: {names}. HR quyết định có sàng lọc không.",
                "targets": []}
    if item_autonomy != "auto":
        names = ", ".join(m["title"] for m in good)
        return {"status": "needs_review", "reason": f"Đề xuất sàng lọc cho: {names} (chế độ chỉ gợi ý).", "targets": []}
    return {"status": "screened", "reason": "Phù hợp rõ với: " + ", ".join(m["title"] for m in good)
            + ". Agent tự sàng lọc theo rubric đã khóa.", "targets": [m["job_id"] for m in good]}


def _route_item(db: Session, item: InboxItem, llm, embedder) -> dict:
    """Steps 1-4 for one item. Returns {job_id: rubric_id} the CV should be screened for now."""
    data = Path(item.file_path).read_bytes()
    outcome = process_cv(None, item.original_filename or item.file_path, data)
    if outcome.parse.status != ParseStatus.parsed or outcome.redaction is None:
        item.status, item.reason = "failed", outcome.parse.error_message or "Không đọc được nội dung CV."
        log_action(db, "intake_agent", "cv_unreadable", None, "inbox_item", str(item.id), f"CV #{item.id}: {item.reason}")
        return {}
    segments = outcome.redaction.segments
    item.redacted_segments = [s.model_dump() for s in segments]
    item.injection_suspected = bool(outcome.injection)

    earlier = db.execute(select(InboxItem.id).where(InboxItem.file_sha256 == item.file_sha256, InboxItem.id != item.id,
                                                    InboxItem.status != "failed").limit(1)).scalar_one_or_none()
    if earlier is not None:
        item.status, item.reason = "duplicate", f"CV này đã được nhận trước đó (hồ sơ #{earlier})."
        log_action(db, "intake_agent", "cv_duplicate", None, "inbox_item", str(item.id), f"CV #{item.id}: trùng hồ sơ #{earlier}")
        return {}

    llm_error = None
    try:
        routed = routing.route_segments(db, segments, llm, embedder)
    except AppError as exc:  # no open position at all
        item.routing, item.status, item.reason = None, "talent_pool", exc.message
        log_action(db, "intake_agent", "cv_to_pool", None, "inbox_item", str(item.id), f"CV #{item.id}: {exc.message}")
        return {}
    except LLMError as exc:
        llm_error = str(exc)
        positions = routing.open_positions(db)
        ranking, method, vec = routing.rank_positions("\n".join(s.text for s in segments), positions, embedder)
        routed = {"ranking": [{k: r[k] for k in ("job_id", "rubric_id", "title", "similarity")} for r in ranking],
                  "shortlist": [r["job_id"] for r in ranking[: routing.TOP_K]], "similarity_method": method,
                  "decision": None, "cv_vector": vec}
    item.embedding = routed.pop("cv_vector")
    item.routing = routed
    step = decide_next_step(item.autonomy, item.injection_suspected, routed["decision"], llm_error)

    targets = {}
    skipped = []
    for job_id in step["targets"]:
        prev = _already_screened(db, item.file_sha256, job_id)
        if prev is not None:
            skipped.append((job_id, prev))
            continue
        targets[job_id] = next(r["rubric_id"] for r in routed["ranking"] if r["job_id"] == job_id)
    if step["status"] == "screened" and not targets:
        step = {"status": "duplicate", "reason": "CV này đã được sàng lọc cho vị trí phù hợp trước đó (lượt "
                + ", ".join(f"#{r}" for _, r in skipped) + ")."}
    item.status, item.reason = step["status"], step["reason"]
    summary = {"screened": "tự sàng lọc", "needs_review": "chờ HR xem", "talent_pool": "đưa vào kho ứng viên",
               "duplicate": "bỏ qua vì đã sàng lọc"}[item.status]
    log_action(db, "intake_agent", f"cv_{item.status}", targets and next(iter(targets)) or None, "inbox_item", str(item.id),
               f"CV #{item.id}: {summary}. {item.reason}",
               {"matches": [{k: m[k] for k in ("job_id", "fit")} for m in (routed["decision"] or {}).get("matches", [])],
                "similarity_method": routed["similarity_method"]})
    return targets


def _screen(item_files: dict[int, list[InboxItem]], llm, session_factory) -> dict[int, list[int]]:
    """Creates and runs screening runs (normal workflow, locked rubric), grouped by rubric, <= max per run.
    Returns {item_id: [run ids]}."""
    per_run = get_settings().max_cvs_per_run
    out: dict[int, list[int]] = {}
    for rubric_id, items in item_files.items():
        for i in range(0, len(items), per_run):
            chunk = items[i:i + per_run]
            with session_factory() as db:
                run, cv_inputs = runs.create_run(db, rubric_id, [(it.original_filename or "cv",
                                                                  Path(it.file_path).read_bytes()) for it in chunk])
                run_id, job_id = run.id, run.job_id
                log_action(db, "intake_agent", "screening_started", job_id, "screening_run", str(run_id),
                           f"Bắt đầu sàng lọc {len(chunk)} CV từ hộp CV chung theo rubric đã khóa")
                db.commit()
            runs.execute_run(run_id, cv_inputs, llm=llm, session_factory=session_factory)
            for it in chunk:
                out.setdefault(it.id, []).append(run_id)
    return out


def _embedder(embedder):
    if embedder is not DEFAULT:
        return embedder
    try:
        from app.rag.knowledge import get_embedder
        return get_embedder()
    except Exception:
        return None


def process_batch(item_ids: list[int], llm: StructuredLLM | None = None, embedder=DEFAULT,
                  session_factory=SessionLocal) -> None:
    """Background entry point. Never raises: problems are recorded on the items."""
    from app.services.llm import get_llm

    if llm is None:
        try:
            llm = get_llm()
        except LLMError:
            llm = None
    embedder = _embedder(embedder)
    to_screen: dict[int, list[InboxItem]] = {}
    for item_id in item_ids:
        with session_factory() as db:
            item = db.get(InboxItem, item_id)
            try:
                targets = _route_item(db, item, llm, embedder) if llm is not None else {}
                if llm is None:
                    item.status, item.reason = "needs_review", "Chưa cấu hình Gemini; HR chọn vị trí giúp."
            except Exception as exc:  # one bad CV must not stop the batch
                db.rollback()
                item = db.get(InboxItem, item_id)
                item.status, item.reason, targets = "needs_review", f"Lỗi khi xử lý ({type(exc).__name__}).", {}
            db.commit()
            db.refresh(item)
            db.expunge(item)
        for rubric_id in targets.values():
            to_screen.setdefault(rubric_id, []).append(item)
    if to_screen and llm is not None:
        done = _screen(to_screen, llm, session_factory)
        with session_factory() as db:
            for item_id, run_ids in done.items():
                it = db.get(InboxItem, item_id)
                it.run_ids = list(dict.fromkeys(list(it.run_ids or []) + run_ids))
            db.commit()


# ---------------------------------------------------------------- HR actions
def screen_item(db: Session, item_id: int, job_ids: list[int], role: Role) -> tuple[list[tuple[int, list[dict]]], InboxItem]:
    """HR sends an inbox CV to screening for the chosen open positions. Returns runs to execute."""
    item = get_item(db, item_id)
    if item.status in ("processing", "failed"):
        raise AppError("item_not_ready", "CV này chưa sẵn sàng để sàng lọc.", 409)
    if not job_ids:
        raise AppError("no_position", "Chọn ít nhất một vị trí.", 400)
    open_by_job = {p["job_id"]: p for p in routing.open_positions(db)}
    created = []
    for job_id in dict.fromkeys(job_ids):
        pos = open_by_job.get(job_id)
        if pos is None:
            raise AppError("position_not_open", "Vị trí này chưa có rubric đã khóa hoặc đã đóng.", 409)
        prev = _already_screened(db, item.file_sha256, job_id)
        if prev is not None:
            raise AppError("already_screened", f"CV này đã được sàng lọc cho vị trí “{pos['title']}” (lượt #{prev}).", 409)
        run, cv_inputs = runs.create_run(db, pos["rubric_id"], [(item.original_filename or "cv",
                                                                Path(item.file_path).read_bytes())])
        created.append((run.id, cv_inputs))
        item = get_item(db, item_id)
        item.run_ids = list(item.run_ids or []) + [run.id]
        log_action(db, role.value, "inbox_screen_confirmed", job_id, "inbox_item", str(item.id),
                   f"HR chọn sàng lọc CV #{item.id} cho vị trí {pos['title']}")
    item.status = "screened"
    item.reason = "HR đã chọn vị trí sàng lọc."
    item.suggested_job_ids = [j for j in item.suggested_job_ids or [] if j not in job_ids]
    db.commit()
    return created, item


def set_status(db: Session, item_id: int, status: str, role: Role) -> InboxItem:
    if status not in ("dismissed", "talent_pool"):
        raise AppError("invalid_status", "Trạng thái không hợp lệ.", 400)
    item = get_item(db, item_id)
    item.status = status
    item.reason = "HR bỏ qua CV này." if status == "dismissed" else "HR lưu vào kho ứng viên."
    item.suggested_job_ids = [] if status == "dismissed" else item.suggested_job_ids
    log_action(db, role.value, f"inbox_{status}", None, "inbox_item", str(item.id), f"CV #{item.id}: {item.reason}")
    db.commit()
    return item


def get_item(db: Session, item_id: int) -> InboxItem:
    item = db.get(InboxItem, item_id)
    if item is None:
        raise AppError("item_not_found", "Không tìm thấy CV trong hộp CV.", 404)
    return item


# ---------------------------------------------------------------- rediscovery
def rediscover(db: Session, job_id: int, embedder=DEFAULT) -> int:
    """A position was just locked: suggest talent-pool CVs (and CVs waiting for HR) whose closest open
    position is now this one. Uses the stored CV vectors (no LLM call). HR decides; nothing is screened,
    because a recruiter first contacts an old applicant to confirm they are still interested."""
    embedder = _embedder(embedder)
    positions = routing.open_positions(db)
    if not any(p["job_id"] == job_id for p in positions):
        return 0
    title = next(p["title"] for p in positions if p["job_id"] == job_id)
    found = 0
    items = db.execute(select(InboxItem).where(InboxItem.status.in_(("talent_pool", "needs_review")))).scalars().all()
    for item in items:
        text = "\n".join(CVSegment(**s).text for s in item.redacted_segments or [])
        if not text:
            continue
        ranking, _, _ = routing.rank_positions(text, positions, embedder, item.embedding)
        if ranking and ranking[0]["job_id"] == job_id and job_id not in (item.suggested_job_ids or []):
            item.suggested_job_ids = list(item.suggested_job_ids or []) + [job_id]
            found += 1
    if found:
        log_action(db, "rediscovery_agent", "pool_matches_found", job_id, "job", str(job_id),
                   f"Vị trí mới “{title}”: tìm thấy {found} CV cũ phù hợp nhất với vị trí này. "
                   "HR liên hệ ứng viên trước khi sàng lọc.")
    db.commit()
    return found


# ---------------------------------------------------------------- views
def serialize(item: InboxItem, titles: dict[int, str] | None = None) -> dict:
    r = item.routing or {}
    d = r.get("decision") or {}
    titles = titles or {}
    return {
        "id": item.id, "batch_id": item.batch_id, "original_filename": item.original_filename,
        "status": item.status, "status_label": STATUS_VI.get(item.status, item.status), "reason": item.reason,
        "autonomy": item.autonomy, "injection_suspected": item.injection_suspected,
        "summary": d.get("summary"), "matches": d.get("matches", []), "notes": d.get("notes", []),
        "ranking": r.get("ranking", []), "similarity_method": r.get("similarity_method"),
        "suggested": [{"job_id": j, "title": titles.get(j, f"Vị trí #{j}")} for j in item.suggested_job_ids or []],
        "run_ids": item.run_ids or [], "created_at": item.created_at, "updated_at": item.updated_at,
    }


def list_items(db: Session, status: str | None = None) -> list[dict]:
    q = select(InboxItem).order_by(InboxItem.id.desc()).limit(300)
    if status:
        q = q.where(InboxItem.status == status)
    titles = {p["job_id"]: p["title"] for p in routing.open_positions(db)}
    return [serialize(i, titles) for i in db.execute(q).scalars()]
