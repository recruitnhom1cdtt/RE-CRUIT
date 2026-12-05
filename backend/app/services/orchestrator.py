"""Recruitment Orchestrator: business events -> the agent that handles them.

A service emits an event (`cv_uploaded`, `candidate_profile_created`, `job_approved`, ...). The orchestrator stores
it (idempotency key: the same event is never processed twice), runs its handler in the background, records
each agent run, retries a transient failure once, and leaves failed events visible for HR/Admin to retry.
The orchestrator never decides on a candidate: handlers only parse, match and evaluate.
"""

import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Callable

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db.models import AgentRun, WorkflowEvent
from app.db.session import SessionLocal

# One worker: events run one after another (free Gemini quota, no races on the same candidate).
_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="orchestrator")
# Tests: {"sync": True, "llm": FakeLLM, "embedder": None, "session_factory": factory}
overrides: dict = {}
# Events this process has queued or is running. A `running` event that is not here belongs to a worker that is
# gone (the process restarted): `recover()` puts it back in the queue.
_LOCK = threading.Lock()
_QUEUED: set[int] = set()
_ACTIVE: set[int] = set()

EVENT_LABEL = {
    "recruitment_request_created": "Tạo nhu cầu tuyển dụng",
    "jd_submitted_for_approval": "Gửi phê duyệt JD và rubric",
    "job_approved": "Vị trí được phê duyệt và mở",
    "job_changes_requested": "Hiring Manager yêu cầu chỉnh sửa",
    "job_closed": "Vị trí đóng / tạm dừng / hủy",
    "cv_uploaded": "Tải CV vào kho",
    "permission_granted": "Quyền xử lý dữ liệu được xác nhận (quy trình cũ)",
    "permission_revoked": "Quyền xử lý dữ liệu bị rút (quy trình cũ)",
    "cv_processing_requested": "Tiếp tục xử lý CV",
    "candidate_status_changed": "Đổi trạng thái hồ sơ (hạn chế / lưu trữ / mở lại)",
    "candidate_profile_created": "Hồ sơ ứng viên đã chuẩn hóa",
    "candidate_profile_updated": "HR sửa dữ liệu hồ sơ ứng viên",
    "matching_requested": "Yêu cầu matching thủ công",
    "matching_completed": "Matching hoàn tất",
    "evaluation_requested": "HR yêu cầu đánh giá",
    "evaluation_completed": "Đánh giá hoàn tất",
    "candidate_selected_for_job": "HR chọn ứng viên vào vị trí",
    "rediscovery_requested": "Tìm thêm trong kho (bản cũ)",
    "rubric_updated": "Rubric phiên bản mới được khóa",
    "candidate_contact_updated": "Cập nhật liên hệ ứng viên",
}
AGENT_LABEL = {
    "job_creation": "Job Creation Agent",
    "candidate_intelligence": "Candidate Intelligence Agent",
    "candidate_matching": "Candidate Matching Agent",
    "evidence_evaluation": "Evidence Evaluation Agent",
    "recruitment_management": "Recruitment Management Agent",
}


@dataclass
class Ctx:
    llm: object | None
    embedder: object | None
    session_factory: Callable[[], Session]


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _factory():
    return overrides.get("session_factory", SessionLocal)


def ctx() -> Ctx:
    llm = overrides.get("llm")
    if llm is None and "llm" not in overrides:
        try:
            from app.services.llm import get_llm
            llm = get_llm()
        except Exception:
            llm = None
    if "embedder" in overrides:
        embedder = overrides["embedder"]
    else:
        try:
            from app.rag.knowledge import get_embedder
            embedder = get_embedder()
        except Exception:
            embedder = None
    return Ctx(llm=llm, embedder=embedder, session_factory=_factory())


HANDLERS: dict[str, Callable[[Session, WorkflowEvent, Ctx], dict | None]] = {}


def handler(event_type: str):
    def wrap(fn):
        HANDLERS[event_type] = fn
        return fn
    return wrap


def load_handlers() -> None:
    from app.services import matching, pool  # noqa: F401  (modules register their handlers on import)


def emit(db: Session, event_type: str, entity_type: str, entity_id, payload: dict | None = None,
         key: str | None = None) -> WorkflowEvent:
    """Stores the event and commits the caller's work with it, then schedules the handler."""
    load_handlers()
    key = key or f"{event_type}:{entity_type}:{entity_id}:{uuid.uuid4().hex[:8]}"
    existing = db.execute(select(WorkflowEvent).where(WorkflowEvent.idempotency_key == key)).scalar_one_or_none()
    if existing is not None:
        return existing
    status = "pending" if event_type in HANDLERS else "done"
    ev = WorkflowEvent(type=event_type, entity_type=entity_type, entity_id=str(entity_id), payload=payload or {},
                       idempotency_key=key, status=status, attempts=0, result={},
                       finished_at=None if status == "pending" else _now())
    db.add(ev)
    db.commit()
    if status == "pending":
        schedule(ev.id)
    return ev


def schedule(event_id: int) -> None:
    if overrides.get("sync"):
        dispatch(event_id)
        return
    with _LOCK:
        if event_id in _QUEUED or event_id in _ACTIVE:
            return
        _QUEUED.add(event_id)
    _EXECUTOR.submit(dispatch, event_id)


TRANSIENT = ("llm_api_error", "llm_schema_error")


def dispatch(event_id: int) -> None:
    with _LOCK:
        _QUEUED.discard(event_id)
        _ACTIVE.add(event_id)
    try:
        _dispatch(event_id)
    finally:
        with _LOCK:
            _ACTIVE.discard(event_id)


def _dispatch(event_id: int) -> None:
    factory = _factory()
    with factory() as db:
        # Atomic claim: only a `pending` event is taken, so the same event never runs twice.
        claimed = db.execute(update(WorkflowEvent)
                             .where(WorkflowEvent.id == event_id, WorkflowEvent.status == "pending")
                             .values(status="running", attempts=WorkflowEvent.attempts + 1, error=None, started_at=_now()))
        db.commit()
        if claimed.rowcount != 1:
            return
    c = ctx()
    while True:
        with factory() as db:
            ev = db.get(WorkflowEvent, event_id)
            try:
                result = HANDLERS[ev.type](db, ev, c) or {}
                db.commit()
                ev = db.get(WorkflowEvent, event_id)
                ev.status, ev.result, ev.finished_at = "done", result, _now()
                db.commit()
                return
            except Exception as exc:
                db.rollback()
                code = getattr(exc, "code", None)
                ev = db.get(WorkflowEvent, event_id)
                if code in TRANSIENT and ev.attempts < 2:  # one automatic retry for a temporary failure
                    ev.attempts += 1
                    db.commit()
                    time.sleep(2)
                    continue
                ev.status, ev.finished_at = "failed", _now()
                ev.error = (getattr(exc, "message", None) or str(exc) or type(exc).__name__)[:1000]
                db.commit()
                return


def recover(stuck_minutes: int | None = None) -> dict:
    """Puts back in the queue the events a restart interrupted: `pending` events nobody queued, and `running`
    events whose worker is gone (not running in this process and started more than `stuck_minutes` ago, or
    any of them right after start-up). An event interrupted too many times is marked failed for HR to retry."""
    from datetime import timedelta

    from app.core.config import get_settings

    settings = get_settings()
    minutes = settings.event_stuck_minutes if stuck_minutes is None else stuck_minutes
    cutoff = _now() - timedelta(minutes=minutes)
    requeue, failed = [], 0
    with _factory()() as db:
        with _LOCK:
            busy = _QUEUED | _ACTIVE
        for ev in db.execute(select(WorkflowEvent).where(WorkflowEvent.status.in_(("pending", "running")))).scalars():
            if ev.id in busy:
                continue
            if ev.status == "running":
                if ev.started_at is not None and ev.started_at > cutoff:
                    continue
                if ev.attempts >= settings.event_max_attempts:
                    ev.status, ev.finished_at = "failed", _now()
                    ev.error = ("Bị gián đoạn nhiều lần (máy chủ khởi động lại khi đang xử lý). "
                                "Bấm “Chạy lại” ở màn hình Workflow.")
                    failed += 1
                    continue
                ev.status = "pending"
            requeue.append(ev.id)
        db.commit()
    for eid in requeue:
        schedule(eid)
    return {"requeued": len(requeue), "failed": failed}


def start_watchdog(interval_seconds: int = 300) -> None:
    """At start-up, then every few minutes: recover interrupted events (single process, in-memory queue)."""
    def loop():
        first = True
        while True:
            try:
                out = recover(0 if first else None)
                if out["requeued"] or out["failed"]:
                    print("[orchestrator] recovered", out, flush=True)
            except Exception as exc:  # the database may not be up yet: try again later
                print("[orchestrator] recover failed:", exc, flush=True)
            first = False
            time.sleep(interval_seconds)

    threading.Thread(target=loop, name="orchestrator-watchdog", daemon=True).start()


def retry(db: Session, event_id: int) -> WorkflowEvent:
    from app.core.errors import AppError

    ev = db.get(WorkflowEvent, event_id)
    if ev is None:
        raise AppError("event_not_found", "Không tìm thấy sự kiện.", 404)
    if ev.status != "failed":
        raise AppError("event_not_failed", "Chỉ chạy lại được sự kiện bị lỗi.", 409)
    ev.status, ev.attempts = "pending", 0
    db.commit()
    schedule(ev.id)
    return ev


@contextmanager
def agent_run(db: Session, agent: str, event_id: int | None, input_ref: str):
    """Records one agent run; the body sets `run.output_summary`. Errors are recorded and re-raised."""
    run = AgentRun(agent=agent, event_id=event_id, input_ref=input_ref[:200], status="running")
    db.add(run)
    db.commit()
    start = time.monotonic()
    try:
        yield run
    except Exception as exc:
        db.rollback()
        run = db.get(AgentRun, run.id)
        run.status, run.error = "failed", (getattr(exc, "message", None) or str(exc) or type(exc).__name__)[:1000]
        run.finished_at, run.duration_ms = _now(), int((time.monotonic() - start) * 1000)
        db.commit()
        raise
    run.status, run.finished_at, run.duration_ms = "succeeded", _now(), int((time.monotonic() - start) * 1000)
    db.commit()


def serialize_event(ev: WorkflowEvent) -> dict:
    return {"id": ev.id, "type": ev.type, "label": EVENT_LABEL.get(ev.type, ev.type), "entity_type": ev.entity_type,
            "entity_id": ev.entity_id, "status": ev.status, "attempts": ev.attempts, "error": ev.error,
            "result": ev.result, "created_at": ev.created_at, "finished_at": ev.finished_at}


def serialize_run(r: AgentRun) -> dict:
    return {"id": r.id, "event_id": r.event_id, "agent": r.agent, "agent_label": AGENT_LABEL.get(r.agent, r.agent),
            "status": r.status, "input_ref": r.input_ref, "output_summary": r.output_summary, "error": r.error,
            "created_at": r.created_at, "finished_at": r.finished_at, "duration_ms": r.duration_ms}
