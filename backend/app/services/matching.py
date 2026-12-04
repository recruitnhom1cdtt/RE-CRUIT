"""Candidate Matching Agent + Evidence Evaluation Agent (processes C, D, F).

Matching: one candidate against many open positions with a locked rubric (a match is not an application,
BR08); restricted or archived candidates are never matched. Similarity only retrieves and orders candidates;
it is not a hiring probability. Evaluation: the existing evidence workflow on the approved rubric, on exactly
the CV version stored on the match; each result references the CV version and the rubric version (BR12) and a
superseded result is marked stale, never overwritten (BR13). Rediscovery: when a position opens, active
candidates of the pool are re-matched (BR16). Nothing here decides on a candidate.
"""

from datetime import datetime, timezone
from pathlib import Path

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import AppError
from app.core.roles import Role
from app.db.models import (
    Candidate,
    CandidateDocumentVersion,
    CandidateJobMatch,
    CandidateScoreRecord,
    HRFeedback,
    Job,
    PoolCandidate,
    PoolIdentity,
    Rubric,
)
from app.schemas.cv import CVSegment
from app.services import orchestrator, pool, routing, runs
from app.services.agent_log import log_action

MATCH_STATUS_VI = {
    "queued": "Chờ matching", "matching": "Đang matching", "matched": "Phù hợp", "not_matched": "Không phù hợp",
    "evaluation_pending": "Chờ đánh giá", "evaluating": "Đang đánh giá", "evaluated": "Đã đánh giá",
    "needs_hr_review": "Cần HR xem", "error": "Lỗi", "stale": "Cần đánh giá lại",
}
FIT_VI = {"good": "Phù hợp", "partial": "Phù hợp một phần", "none": "Không phù hợp"}
ORIGIN_VI = {"intake": "CV mới tải lên", "rediscovery": "Vị trí mới mở (tìm lại trong kho)",
             "manual": "HR yêu cầu matching lại", "legacy": "Hệ thống cũ"}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _segments(ver: CandidateDocumentVersion) -> list[CVSegment]:
    return [CVSegment(**s) for s in (ver.redacted_segments or [])]


def _locked_rubric(db: Session, job_id: int) -> Rubric | None:
    return db.execute(select(Rubric).where(Rubric.job_id == job_id, Rubric.status == "approved_locked")
                      .order_by(Rubric.version.desc()).limit(1)).scalar_one_or_none()


def allowed_jobs(db: Session, pc_id: int) -> list[int]:
    """Open positions with an approved, locked rubric; none for a restricted or archived candidate."""
    if pool.is_inactive(db.get(PoolCandidate, pc_id)):
        return []
    jobs = db.execute(select(Job).where(Job.status == "open", Job.archived.is_(False))).scalars().all()
    return [j.id for j in jobs if _locked_rubric(db, j.id) is not None]


def _profile_for_version(db: Session, pc_id: int, ver_id: int) -> dict | None:
    """The latest normalized profile built from this CV version (HR corrections included)."""
    from app.db.models import CandidateProfileVersion
    p = db.execute(select(CandidateProfileVersion).where(CandidateProfileVersion.pool_candidate_id == pc_id,
                                                         CandidateProfileVersion.source_version_id == ver_id)
                   .order_by(CandidateProfileVersion.version.desc()).limit(1)).scalar_one_or_none()
    return p.structured if p is not None and p.structured else None


def _upsert(db: Session, pc_id: int, job_id: int, origin: str) -> CandidateJobMatch:
    m = db.execute(select(CandidateJobMatch).where(CandidateJobMatch.pool_candidate_id == pc_id,
                                                   CandidateJobMatch.job_id == job_id)).scalar_one_or_none()
    if m is None:
        m = CandidateJobMatch(pool_candidate_id=pc_id, job_id=job_id, origin=origin, status="queued", quotes=[])
        db.add(m)
        db.flush()
    return m


# ---------------------------------------------------------------- special requirements (Python only)
def _attributes(db: Session, ver: CandidateDocumentVersion) -> dict:
    """Personal attributes stated in this CV version's original text, read once and kept (HR-only)."""
    if ver.protected_attributes is not None:
        return ver.protected_attributes
    from app import tools
    from app.services.protected import extract_attributes

    found: dict = {}
    try:
        parse = tools.call("parse_document", filename=ver.original_filename or f"cv.{ver.file_type}",
                           data=pool.cv_file(db, ver).read_bytes())
        found = extract_attributes([s.text for s in parse.segments])
    except Exception:  # unreadable file: nothing is assumed, HR checks
        return {}
    ver.protected_attributes = found
    return found


def special_check(db: Session, job_id: int, ver: CandidateDocumentVersion | None) -> dict | None:
    """The position's special requirements against one CV version. None when the position declared none:
    then the attributes are never read."""
    from app.services.protected import check

    job = db.get(Job, job_id)
    reqs = (job.special_requirements or []) if job else []
    if not reqs or ver is None:
        return None
    return check(reqs, _attributes(db, ver))


def _filter_reason(chk: dict) -> str:
    from app.services.protected import failed_text

    return f"Không đạt yêu cầu đặc thù HR khai báo: {failed_text(chk)}."


def apply_special_requirements(db: Session, job_id: int) -> dict:
    """Re-checks every candidate matched to the position after HR changed its special requirements.
    A clear miss leaves the candidate out (not_matched); a candidate filtered out earlier who now passes goes
    back to HR's review queue. Evaluations already made are kept."""
    filtered = restored = 0
    for m in db.execute(select(CandidateJobMatch).where(CandidateJobMatch.job_id == job_id)).scalars():
        ver = db.get(CandidateDocumentVersion, m.cv_version_id) if m.cv_version_id else None
        before = m.special_check or {}
        chk = special_check(db, job_id, ver)
        if chk is not None and chk["result"] == "fail":
            chk["filtered"] = before.get("filtered", False) or m.status not in ("not_matched",)
            if m.status not in ("not_matched", "matching", "evaluating"):
                m.status, m.reason = "not_matched", _filter_reason(chk)
                filtered += 1
        elif before.get("filtered") and m.status == "not_matched":
            m.status = "needs_hr_review"
            m.reason = "Đã đạt yêu cầu đặc thù sau khi HR đổi cấu hình; HR xem để đánh giá."
            restored += 1
        m.special_check = chk
    db.commit()
    return {"filtered": filtered, "restored": restored}


def _already_evaluated(m: CandidateJobMatch, ver_id: int, rubric_id: int | None) -> bool:
    return m.status == "evaluated" and m.cv_version_id == ver_id and m.rubric_id == rubric_id and m.evaluation_id


def match_candidate(db: Session, pc_id: int, c, event_id: int | None, origin: str = "intake",
                    only_job_ids: list[int] | None = None) -> dict:
    """Candidate Matching Agent: shortlist by similarity, then the LLM proposes fits with quotes that Python
    verifies. Good fits go on to evaluation; partial fits wait for HR."""
    pc = db.get(PoolCandidate, pc_id)
    ver = pool.latest_version(db, pc_id)
    if pc is None or ver is None or ver.status != "completed":
        return {"status": "not_ready"}
    allowed = allowed_jobs(db, pc_id)
    if only_job_ids is not None:
        allowed = [j for j in allowed if j in only_job_ids]
    if not allowed:
        log_action(db, "candidate_matching", "matching_skipped", None, "pool_candidate", str(pc_id),
                   f"{pool.code(pc_id)}: không có vị trí đang mở có rubric đã khóa (hoặc hồ sơ bị hạn chế).")
        db.commit()
        return {"status": "no_allowed_jobs"}
    with orchestrator.agent_run(db, "candidate_matching", event_id, f"pool_candidate:{pc_id}") as run:
        routed = routing.route_segments(db, _segments(ver), c.llm, c.embedder, cv_vec=pc.embedding, only_job_ids=allowed)
        decision = routed["decision"] or {"matches": [], "notes": []}
        by_job = {m["job_id"]: m for m in decision["matches"]}
        sim = {r["job_id"]: r for r in routed["ranking"]}
        to_evaluate, summary = [], []
        for job_id in routed["shortlist"]:
            m = _upsert(db, pc_id, job_id, origin)
            rubric = _locked_rubric(db, job_id)
            if _already_evaluated(m, ver.id, rubric.id if rubric else None):
                continue  # same CV version and rubric: no second evaluation (idempotent)
            d = by_job.get(job_id)
            m.similarity, m.cv_version_id, m.rubric_id, m.error = sim[job_id]["similarity"], ver.id, (rubric.id if rubric else None), None
            if routed["decision"] is None:
                m.status, m.fit, m.reason, m.quotes = "needs_hr_review", None, "AI chưa đánh giá được độ phù hợp; HR xem.", []
            elif d is None:
                m.status, m.fit, m.reason, m.quotes = "not_matched", "none", "AI không thấy phù hợp với vị trí này.", []
            else:
                m.fit, m.reason, m.quotes = d["fit"], d["reason"], d["quotes"]
                if ver.injection_suspected:
                    m.status = "needs_hr_review"
                    m.reason = "CV có dấu hiệu chứa câu lệnh nhắm vào AI; HR xem trước khi đánh giá. " + (d["reason"] or "")
                elif d["fit"] == "good":
                    m.status = "evaluation_pending"
                    to_evaluate.append(m.id)
                else:
                    m.status = "needs_hr_review"
            chk = special_check(db, job_id, ver)
            if chk is not None and chk["result"] == "fail" and m.status != "not_matched":
                chk["filtered"] = True
                m.status, m.reason = "not_matched", _filter_reason(chk)
                if m.id in to_evaluate:
                    to_evaluate.remove(m.id)
            m.special_check = chk
            summary.append(f"{sim[job_id]['title']}: {MATCH_STATUS_VI[m.status]}")
        run.output_summary = f"{pool.code(pc_id)} ↔ {len(routed['shortlist'])} vị trí. " + "; ".join(summary)
        db.commit()
    orchestrator.emit(db, "matching_completed", "pool_candidate", pc_id,
                      {"to_evaluate": to_evaluate, "origin": origin})
    if to_evaluate:
        evaluate_matches(db, to_evaluate, c, event_id)
    return {"status": "matched", "to_evaluate": to_evaluate}


def evaluate_matches(db: Session, match_ids: list[int], c, event_id: int | None = None) -> dict:
    """Evidence Evaluation Agent: runs the evidence workflow per rubric on the stored CV versions."""
    by_rubric: dict[int, list[CandidateJobMatch]] = {}
    for mid in match_ids:
        m = db.get(CandidateJobMatch, mid)
        if m is None:
            continue
        rubric = _locked_rubric(db, m.job_id)
        # Exactly the CV version the match was made on, never "whatever is latest now".
        ver = db.get(CandidateDocumentVersion, m.cv_version_id) if m.cv_version_id else None
        if rubric is None or ver is None or ver.status != "completed":
            m.status, m.error = "error", "Thiếu rubric đã khóa hoặc phiên bản CV đã đối sánh."
            continue
        if (m.special_check or {}).get("result") == "fail":
            m.status, m.reason = "not_matched", _filter_reason(m.special_check)
            continue
        if pool.is_inactive(db.get(PoolCandidate, m.pool_candidate_id)):
            m.status, m.error = "stale", "Hồ sơ bị hạn chế hoặc đã lưu trữ."
            continue
        if m.rubric_id != rubric.id:
            # The match (fit, reason, quotes) was made against another rubric: never evaluate it with the new
            # one silently. HR's "re-evaluate" runs matching again on the current CV and rubric first.
            m.status = "stale"
            m.error = "Rubric của vị trí đã đổi sau lần matching này. Bấm “Đánh giá lại” để matching và đánh giá theo rubric mới."
            continue
        try:
            pool.cv_file(db, ver)
        except AppError as exc:
            m.status, m.error = "error", exc.message
            continue
        by_rubric.setdefault(rubric.id, []).append(m)
    db.commit()
    done = []
    for rubric_id, ms in by_rubric.items():
        with orchestrator.agent_run(db, "evidence_evaluation", event_id, f"rubric:{rubric_id}") as arun:
            inputs = []
            for m in ms:
                ver = db.get(CandidateDocumentVersion, m.cv_version_id)
                inputs.append({"file_path": str(pool.cv_file(db, ver)), "file_type": ver.file_type,
                               "original_filename": ver.original_filename,
                               "link": {"pool_candidate_id": m.pool_candidate_id, "cv_version_id": ver.id, "match_id": m.id},
                               "skip_structure": True,
                               "structured": _profile_for_version(db, m.pool_candidate_id, ver.id)})
            run = runs.create_pool_run(db, rubric_id, inputs)
            for m in ms:
                m.status, m.run_id = "evaluating", run.id
            db.commit()
            runs.execute_run(run.id, inputs, c.llm, c.session_factory)
            db.expire_all()
            ok = 0
            for m in ms:
                m = db.get(CandidateJobMatch, m.id)
                ev = db.execute(select(Candidate).where(Candidate.match_id == m.id, Candidate.run_id == run.id)
                                .limit(1)).scalar_one_or_none()
                scored = ev is not None and db.get(CandidateScoreRecord, (run.id, ev.id)) is not None
                if ev is not None:
                    m.evaluation_id = ev.id
                    for old in db.execute(select(Candidate).where(Candidate.pool_candidate_id == m.pool_candidate_id,
                                                                  Candidate.id != ev.id,
                                                                  Candidate.run_id.in_(runs_for_job(m.job_id)))).scalars():
                        old.stale = True
                if scored:
                    m.status, m.error = "evaluated", None
                    ok += 1
                    done.append(m.id)
                else:
                    m.status = "error"
                    m.error = (ev.screening_error or ev.parse_error) if ev is not None else "Không đánh giá được CV."
            arun.output_summary = f"Đánh giá {ok}/{len(ms)} ứng viên theo rubric #{rubric_id} (lượt chạy #{run.id})."
            db.commit()
        orchestrator.emit(db, "evaluation_completed", "screening_run", run.id, {"matches": [m.id for m in ms]})
    return {"evaluated": done}


def runs_for_job(job_id: int):
    from app.db.models import ScreeningRun
    return select(ScreeningRun.id).where(ScreeningRun.job_id == job_id)


# ---------------------------------------------------------------- event handlers
@orchestrator.handler("candidate_profile_created")
def on_profile_created(db: Session, ev, c) -> dict:
    return match_candidate(db, int(ev.entity_id), c, ev.id, origin="intake")


@orchestrator.handler("matching_requested")
def on_matching_requested(db: Session, ev, c) -> dict:
    return match_candidate(db, int(ev.entity_id), c, ev.id, origin="manual")


def outdated(db: Session, m: CandidateJobMatch) -> bool:
    """The match was made on another CV version or another rubric than the current ones."""
    latest = pool.latest_version(db, m.pool_candidate_id)
    rubric = _locked_rubric(db, m.job_id)
    return (m.cv_version_id is None
            or (latest is not None and latest.status == "completed" and latest.id != m.cv_version_id)
            or (rubric is not None and m.rubric_id != rubric.id))


@orchestrator.handler("evaluation_requested")
def on_evaluation_requested(db: Session, ev, c) -> dict:
    """HR asked to (re-)evaluate one candidate for one position. If the CV or the rubric changed since the
    match, matching runs again first, so fit, reason, quotes, CV version and rubric all belong together; the
    evidence evaluation then uses exactly that pair. HR asked explicitly, so the evaluation runs whatever the
    fit, unless the position's special requirements filter the CV out."""
    m = db.get(CandidateJobMatch, int(ev.entity_id))
    if m is None:
        return {"status": "match_not_found"}
    if outdated(db, m):
        before = (m.cv_version_id, m.rubric_id)
        match_candidate(db, m.pool_candidate_id, c, ev.id, origin="manual", only_job_ids=[m.job_id])
        db.expire_all()
        m = db.get(CandidateJobMatch, m.id)
        log_action(db, "candidate_matching", "rematched_before_evaluation", m.job_id, "match", str(m.id),
                   f"{pool.code(m.pool_candidate_id)}: matching lại trước khi đánh giá (CV/rubric đã đổi).")
        db.commit()
        if (m.cv_version_id, m.rubric_id) == before:
            m.status = "error"
            m.error = "Không matching lại được: vị trí không còn mở, hồ sơ bị hạn chế hoặc CV chưa xử lý xong."
            db.commit()
            return {"rematched": False, "status": m.status}
        if m.status in ("evaluated", "evaluating"):
            return {"rematched": True, "status": m.status}
        if (m.special_check or {}).get("result") == "fail":
            return {"rematched": True, "status": m.status}
    return evaluate_matches(db, [m.id], c, ev.id)


@orchestrator.handler("rubric_updated")
def on_rubric_updated(db: Session, ev, c) -> dict:
    """A new rubric version was locked: results on the older version are kept but marked stale (BR13)."""
    job_id, rubric_id = int(ev.entity_id), ev.payload.get("rubric_id")
    n = 0
    for m in db.execute(select(CandidateJobMatch).where(CandidateJobMatch.job_id == job_id,
                                                        CandidateJobMatch.rubric_id != rubric_id)).scalars():
        if m.status in ("evaluated", "evaluation_pending", "needs_hr_review", "error"):
            m.status = "stale"
            n += 1
    for e in db.execute(select(Candidate).where(Candidate.run_id.in_(runs_for_job(job_id)))).scalars():
        e.stale = True
    db.commit()
    return {"stale_matches": n}


def _job_vector(db: Session, job_id: int, embedder) -> tuple[dict | None, list[float] | None]:
    positions = routing.open_positions(db, [job_id])
    if not positions:
        return None, None
    if embedder is None:
        return positions[0], None
    try:
        return positions[0], routing._profile_vecs(embedder, positions)[0]
    except Exception:
        return positions[0], None


@orchestrator.handler("job_approved")
def on_job_approved(db: Session, ev, c) -> dict:
    """Rediscovery: when a position opens, the closest candidates of the pool are checked automatically."""
    from app.core.config import get_settings

    return rediscover(db, int(ev.entity_id), c, ev.id, get_settings().rediscovery_top_n)


@orchestrator.handler("rediscovery_requested")
def on_rediscovery_requested(db: Session, ev, c) -> dict:
    return rediscover(db, int(ev.entity_id), c, ev.id, int(ev.payload.get("limit") or 5))


def _unchecked(db: Session, job_id: int) -> list[PoolCandidate]:
    """Active candidates with a processed CV that the matching agent has not checked for this position yet."""
    checked = set(db.execute(select(CandidateJobMatch.pool_candidate_id).where(
        CandidateJobMatch.job_id == job_id, CandidateJobMatch.status != "stale")).scalars())
    out = []
    for pc in db.execute(select(PoolCandidate).where(PoolCandidate.status == "active")).scalars().all():
        ver = pool.latest_version(db, pc.id)
        if ver is not None and ver.status == "completed" and pc.id not in checked:
            out.append(pc)
    return out


def pool_coverage(db: Session, job_id: int) -> dict:
    """How much of the pool the matching agent has looked at for this position. Candidates not checked are
    not "not suitable": they were simply not looked at (free LLM quota)."""
    unchecked = len(_unchecked(db, job_id))
    checked = db.execute(select(func.count(CandidateJobMatch.id)).where(
        CandidateJobMatch.job_id == job_id, CandidateJobMatch.status != "stale")).scalar_one()
    return {"checked": checked, "unchecked": unchecked}


def rediscover(db: Session, job_id: int, c, event_id: int | None, limit: int) -> dict:
    """Ranks the not-yet-checked candidates of the pool by their stored profile (no new upload) and lets the
    matching agent check the closest `limit` of them. Asking again continues with the next ones."""
    position, jvec = _job_vector(db, job_id, c.embedder)
    if position is None:
        return {"status": "no_locked_rubric"}
    with orchestrator.agent_run(db, "candidate_matching", event_id, f"job:{job_id}") as run:
        scored = []
        for pc in _unchecked(db, job_id):
            ver = pool.latest_version(db, pc.id)
            text = "\n".join(s["text"] for s in ver.redacted_segments or [])
            if jvec is not None and pc.embedding:
                s = routing._cosine(pc.embedding, jvec)
            else:
                s = routing._keyword_overlap(text, position["profile"])
            scored.append((s, pc.id))
        scored.sort(key=lambda x: (-x[0], x[1]))
        top = scored[:max(1, limit)]
        run.output_summary = (f"Tìm trong kho cho vị trí #{job_id}: {len(scored)} ứng viên chưa được xem; "
                              f"xem kỹ {len(top)} người có hồ sơ gần nhất. {len(scored) - len(top)} người chưa xem "
                              "(chưa xem, không phải không phù hợp).")
        db.commit()
    for _, pc_id in top:
        try:
            match_candidate(db, pc_id, c, event_id, origin="rediscovery", only_job_ids=[job_id])
        except Exception as exc:  # one candidate failing never stops the others
            m = _upsert(db, pc_id, job_id, "rediscovery")
            m.status, m.error = "error", (getattr(exc, "message", None) or str(exc))[:500]
            db.commit()
    return {"eligible": len(scored), "checked": len(top), "left": len(scored) - len(top)}


def request_rediscovery(db: Session, job_id: int, limit: int, role: Role) -> dict:
    from app.core.config import get_settings

    job = db.get(Job, job_id)
    if job is None:
        raise AppError("job_not_found", "Không tìm thấy vị trí.", 404)
    if job.status != "open" or _locked_rubric(db, job_id) is None:
        raise AppError("job_not_open", "Chỉ tìm trong kho cho vị trí đang mở có rubric đã khóa.", 409)
    limit = max(1, min(limit, get_settings().rediscovery_batch_max))
    log_action(db, role.value, "rediscovery_requested", job_id, "job", str(job_id),
               f"HR yêu cầu xem thêm {limit} ứng viên trong kho cho vị trí #{job_id}.")
    orchestrator.emit(db, "rediscovery_requested", "job", job_id, {"limit": limit, "role": role.value})
    return pool_coverage(db, job_id)


# ---------------------------------------------------------------- HR actions on matches
def request_evaluation(db: Session, match_id: int, role: Role) -> CandidateJobMatch:
    m = db.get(CandidateJobMatch, match_id)
    if m is None:
        raise AppError("match_not_found", "Không tìm thấy cặp ứng viên – vị trí.", 404)
    pool.ensure_active(db.get(PoolCandidate, m.pool_candidate_id), "đánh giá")
    job = db.get(Job, m.job_id)
    if job.status != "open":
        raise AppError("job_not_open", "Vị trí không ở trạng thái đang mở.", 409)
    if _locked_rubric(db, m.job_id) is None:
        raise AppError("rubric_not_locked", "Vị trí chưa có rubric đã khóa.", 409)
    latest = pool.latest_version(db, m.pool_candidate_id)
    if latest is None or latest.status != "completed":
        raise AppError("cv_not_ready", "CV của ứng viên chưa xử lý xong.", 409)
    # The version is NOT switched here: if the CV or the rubric changed, the handler runs matching again first
    # (fit, reason and quotes must come from the same CV and rubric as the evaluation).
    m.status, m.error = "evaluation_pending", None
    log_action(db, role.value, "evaluation_requested", m.job_id, "match", str(m.id),
               f"HR yêu cầu đánh giá {pool.code(m.pool_candidate_id)} cho vị trí #{m.job_id}")
    orchestrator.emit(db, "evaluation_requested", "match", m.id, {"role": role.value})
    return m


def request_matching(db: Session, pc_id: int, role: Role) -> None:
    pool.ensure_active(pool.get_candidate(db, pc_id), "matching")
    log_action(db, role.value, "matching_requested", None, "pool_candidate", str(pc_id),
               f"HR yêu cầu matching lại {pool.code(pc_id)}")
    orchestrator.emit(db, "matching_requested", "pool_candidate", pc_id, {"role": role.value})


# ---------------------------------------------------------------- read
def _evaluation(db: Session, eid: str | None) -> dict | None:
    if not eid:
        return None
    e = db.get(Candidate, eid)
    if e is None:
        return None
    sc = db.get(CandidateScoreRecord, (e.run_id, e.id))
    must = list((sc.must_have_flags if sc else None) or [])
    fb = db.execute(select(HRFeedback).where(HRFeedback.evaluation_id == eid).order_by(HRFeedback.id.desc())
                    .limit(1)).scalar_one_or_none()
    return {"id": e.id, "run_id": e.run_id, "stale": e.stale, "total_score": sc.total_score if sc else None,
            "must_have_missing": must, "feedback": ({"agree": fb.agree, "reason": fb.reason} if fb else None),
            "error": e.screening_error or e.parse_error}


def serialize(db: Session, m: CandidateJobMatch, role: Role) -> dict:
    job = db.get(Job, m.job_id)
    rubric = db.get(Rubric, m.rubric_id) if m.rubric_id else None
    ver = db.get(CandidateDocumentVersion, m.cv_version_id) if m.cv_version_id else None
    ident = db.get(PoolIdentity, m.pool_candidate_id)
    contact = pool._contact_status(db, m.pool_candidate_id, m.job_id)
    return {
        "id": m.id, "pool_candidate_id": m.pool_candidate_id, "candidate_code": pool.code(m.pool_candidate_id),
        "candidate_name": ident.full_name if ident else None, "job_id": m.job_id,
        "job_title": routing._title(db, job) if job else None, "job_status": job.status if job else None,
        "status": m.status, "status_label": MATCH_STATUS_VI.get(m.status, m.status),
        "origin": m.origin, "origin_label": ORIGIN_VI.get(m.origin, m.origin),
        "fit": m.fit, "fit_label": FIT_VI.get(m.fit) if m.fit else None,
        "similarity": m.similarity, "reason": m.reason, "quotes": m.quotes or [],
        "cv_version": ver.version if ver else None, "cv_version_id": m.cv_version_id,
        "rubric_id": m.rubric_id, "rubric_version": rubric.version if rubric else None,
        "run_id": m.run_id, "evaluation": _evaluation(db, m.evaluation_id), "error": m.error,
        "special_check": m.special_check,
        "contact": contact, "updated_at": m.updated_at, "created_at": m.created_at,
    }


def list_matches(db: Session, role: Role, job_id: int | None = None, status: str | None = None,
                 pc_id: int | None = None) -> list[dict]:
    stmt = select(CandidateJobMatch).order_by(CandidateJobMatch.updated_at.desc())
    if job_id is not None:
        stmt = stmt.where(CandidateJobMatch.job_id == job_id)
    if pc_id is not None:
        stmt = stmt.where(CandidateJobMatch.pool_candidate_id == pc_id)
    if status:
        stmt = stmt.where(CandidateJobMatch.status == status)
    out = [serialize(db, m, role) for m in db.execute(stmt).scalars()]
    out.sort(key=lambda x: (x["status"] == "not_matched", -((x["evaluation"] or {}).get("total_score") or -1),
                            -(x["similarity"] or 0)))
    return out
