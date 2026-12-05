"""Candidate Matching Agent + Evidence Evaluation Agent (processes C, D, F).

HR-controlled selection: a CV in the pool belongs to no position. HR picks candidates from the pool for an
open position and confirms; only then (event `candidate_selected_for_job`) the matching agent checks them
against that position. Nothing scans the whole pool: not on upload, not when a position opens. A match is not
an application (BR08); restricted or archived candidates are never matched. Evaluation: the evidence workflow on
the approved rubric, on exactly the CV version stored on the match; each result references the CV version and
the rubric version (BR12). When the CV or the rubric changes, affected results are marked stale, never
overwritten (BR13), and HR re-evaluates the ones they choose. Nothing here decides on a candidate.
"""

import uuid
from datetime import datetime, timezone

from sqlalchemy import select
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
from app.services.protected import clean_check
from app.services import orchestrator, pool, routing, runs
from app.services.agent_log import log_action

MATCH_STATUS_VI = {
    "queued": "Chờ matching", "matching": "Đang matching", "matched": "Phù hợp", "not_matched": "Không phù hợp",
    "evaluation_pending": "Chờ đánh giá", "evaluating": "Đang đánh giá", "evaluated": "Đã đánh giá",
    "needs_hr_review": "Cần HR xem xét", "error": "Lỗi", "stale": "Cần đánh giá lại", "removed": "Đã bỏ khỏi vị trí",
}
FIT_VI = {"good": "Phù hợp", "partial": "Phù hợp một phần", "none": "Không phù hợp"}
ORIGIN_VI = {"hr_selected": "HR chọn từ Candidate Pool", "manual": "HR yêu cầu matching lại",
             "intake": "Tự động khi tải CV (bản cũ)", "rediscovery": "Tự động khi mở vị trí (bản cũ)",
             "legacy": "Hệ thống cũ"}
SELECTION_VI = {"hr_selected": "HR chọn", "system": "Tự động (bản cũ)"}
MATCHING_STATUS_VI = {"queued": "Chờ matching", "matching": "Đang matching", "matched": "Đã matching",
                      "not_matched": "Không phù hợp", "needs_hr_review": "Cần HR xem xét", "stale": "Cần matching lại",
                      "error": "Lỗi", "removed": "Đã bỏ khỏi vị trí"}
EVALUATION_STATUS_VI = {"not_started": "Chưa đánh giá", "pending": "Chờ đánh giá", "evaluating": "Đang đánh giá",
                        "evaluated": "Đã đánh giá", "stale": "Cần đánh giá lại", "error": "Lỗi"}
# Matches still being worked on by an agent: never removed or re-queued under its feet.
BUSY = ("queued", "matching", "evaluation_pending", "evaluating")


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
    from app.services.protected import EXTRACT_VERSION

    if ver.protected_attributes is not None and ver.protected_attributes.get("_v") == EXTRACT_VERSION:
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
    from app.services.protected import active, check

    job = db.get(Job, job_id)
    reqs = active(job.special_requirements) if job else []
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
    for m in db.execute(select(CandidateJobMatch).where(CandidateJobMatch.job_id == job_id,
                                                        CandidateJobMatch.status != "removed")).scalars():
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


def version_embedding(pc: PoolCandidate, ver: CandidateDocumentVersion) -> list[float] | None:
    """The stored embedding, only if it was made from this CV version. Otherwise None: routing embeds this
    version's text again or falls back to keywords; an older CV's embedding is never used."""
    prof = pc.profile or {}
    made_from = prof.get("embedding_version_id", prof.get("source_version_id"))
    return pc.embedding if pc.embedding and made_from == ver.id else None


def selected_jobs(db: Session, pc_id: int) -> list[int]:
    """Positions HR selected this candidate for (not removed)."""
    return list(db.execute(select(CandidateJobMatch.job_id).where(CandidateJobMatch.pool_candidate_id == pc_id,
                                                                  CandidateJobMatch.status != "removed")).scalars())


def match_candidate(db: Session, pc_id: int, c, event_id: int | None, origin: str = "hr_selected",
                    only_job_ids: list[int] | None = None) -> dict:
    """Candidate Matching Agent, on the positions HR selected the candidate for (all of them by default, never
    other ones): the LLM proposes fits with quotes that Python verifies. Good fits go on to evaluation;
    partial fits wait for HR."""
    pc = db.get(PoolCandidate, pc_id)
    ver = pool.latest_version(db, pc_id)
    if pc is None or ver is None or ver.status != "completed":
        return {"status": "not_ready"}
    chosen = selected_jobs(db, pc_id)
    if only_job_ids is not None:
        chosen = [j for j in chosen if j in only_job_ids]
    allowed = [j for j in allowed_jobs(db, pc_id) if j in chosen]
    if not allowed:
        log_action(db, "candidate_matching", "matching_skipped", None, "pool_candidate", str(pc_id),
                   f"{pool.code(pc_id)}: không có vị trí đang mở có rubric đã khóa (hoặc hồ sơ bị hạn chế).")
        db.commit()
        return {"status": "no_allowed_jobs"}
    for m in db.execute(select(CandidateJobMatch).where(CandidateJobMatch.pool_candidate_id == pc_id,
                                                        CandidateJobMatch.job_id.in_(allowed),
                                                        CandidateJobMatch.status != "removed")).scalars():
        m.status, m.error = "matching", None  # per-CV progress for HR
    db.commit()
    cv_vec = version_embedding(pc, ver)
    with orchestrator.agent_run(db, "candidate_matching", event_id, f"pool_candidate:{pc_id}") as run:
        routed = routing.route_segments(db, _segments(ver), c.llm, c.embedder, cv_vec=cv_vec,
                                        only_job_ids=allowed, top_k=len(allowed))
        decision = routed["decision"] or {"matches": [], "notes": []}
        by_job = {m["job_id"]: m for m in decision["matches"]}
        sim = {r["job_id"]: r for r in routed["ranking"]}
        to_evaluate, summary = [], []
        for job_id in routed["shortlist"]:
            m = _upsert(db, pc_id, job_id, origin)
            db.refresh(m)  # HR may have removed it while the agent was working
            if m.status == "removed":
                continue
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
            if chk is not None and chk["result"] == "review" and m.status == "evaluation_pending":
                # Gender differs from what HR declared, or the CV states a value inconsistently: never a reason to
                # drop the candidate automatically; HR looks at it and decides whether to evaluate.
                m.status = "needs_hr_review"
                m.reason = ("Yêu cầu đặc thù cần HR xem xét (giới tính khác khai báo hoặc CV ghi mâu thuẫn): "
                            "không tự loại. " + (m.reason or ""))
                to_evaluate.remove(m.id)
            m.special_check = chk
            summary.append(f"{sim[job_id]['title']}: {MATCH_STATUS_VI[m.status]}")
        source = (f"embedding của CV phiên bản {ver.version}" if routed.get("similarity_method") == "embedding"
                  else "từ khóa (không có embedding của phiên bản này)")
        run.output_summary = (f"{pool.code(pc_id)} (CV phiên bản {ver.version}, so khớp bằng {source}) ↔ "
                              f"{len(routed['shortlist'])} vị trí. " + "; ".join(summary))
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
        if m is None or m.status == "removed":
            continue  # HR took the candidate off the position: the queued event does nothing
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
                               "redacted_segments": ver.redacted_segments or [],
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
                if m.status == "removed":
                    continue  # removed while being evaluated: stays removed (the result is kept in the run)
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
    """A CV version was processed. Nothing is matched here (the CV belongs to no position): only results of
    this candidate made on an older CV version are marked stale, kept for history, for HR to re-evaluate."""
    pc_id, ver_id = int(ev.entity_id), ev.payload.get("cv_version_id")
    n = 0
    for m in db.execute(select(CandidateJobMatch).where(CandidateJobMatch.pool_candidate_id == pc_id)).scalars():
        if m.status in BUSY or m.status in ("removed", "stale") or m.cv_version_id in (None, ver_id):
            continue
        m.status = "stale"
        m.error = "Ứng viên có CV phiên bản mới. Bấm “Đánh giá lại” để matching và đánh giá theo CV mới."
        for e in db.execute(select(Candidate).where(Candidate.match_id == m.id)).scalars():
            e.stale = True
        n += 1
    if n:
        log_action(db, "candidate_matching", "results_stale_new_cv", None, "pool_candidate", str(pc_id),
                   f"{pool.code(pc_id)}: CV mới, {n} kết quả theo CV cũ chuyển sang “Cần đánh giá lại” (vẫn giữ lịch sử).")
    db.commit()
    return {"stale_matches": n}


@orchestrator.handler("candidate_selected_for_job")
def on_candidate_selected(db: Session, ev, c) -> dict:
    """HR confirmed this candidate for this position: the matching agent checks them (then evaluation)."""
    m = db.get(CandidateJobMatch, int(ev.entity_id))
    if m is None or m.status != "queued":
        return {"status": "skipped"}
    out = match_candidate(db, m.pool_candidate_id, c, ev.id, origin=m.origin or "hr_selected", only_job_ids=[m.job_id])
    db.expire_all()
    m = db.get(CandidateJobMatch, m.id)
    if m is not None and m.status in ("queued", "matching"):
        m.status = "error"
        m.error = "Không matching được: vị trí không còn mở, hồ sơ bị hạn chế hoặc CV chưa xử lý xong."
        db.commit()
    return out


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
    if m.status == "removed":
        return {"status": "removed"}  # HR removed the candidate after asking: nothing runs, nothing is restored
    if outdated(db, m):
        before = (m.cv_version_id, m.rubric_id)
        match_candidate(db, m.pool_candidate_id, c, ev.id, origin="manual", only_job_ids=[m.job_id])
        db.expire_all()
        m = db.get(CandidateJobMatch, m.id)
        if m.status == "removed":
            return {"status": "removed"}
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


# ---------------------------------------------------------------- HR selection from the pool
MAX_SELECT = 50


def select_candidates(db: Session, job_id: int, pc_ids: list[int], role: Role) -> dict:
    """HR confirms candidates picked from the pool for this position. Each one gets a candidate–job match
    (one profile, many positions, never a duplicate) and a `candidate_selected_for_job` event that triggers
    matching. Nothing runs while HR is only searching."""
    job = db.get(Job, job_id)
    if job is None or job.archived:
        raise AppError("job_not_found", "Không tìm thấy vị trí.", 404)
    if job.status != "open" or _locked_rubric(db, job_id) is None:
        raise AppError("job_not_open", "Chỉ thêm ứng viên vào vị trí đang mở có rubric đã khóa.", 409)
    ids = list(dict.fromkeys(int(i) for i in pc_ids))
    if not ids:
        raise AppError("no_candidates", "Chưa chọn ứng viên nào.", 422)
    if len(ids) > MAX_SELECT:
        raise AppError("too_many_candidates", f"Mỗi lần thêm tối đa {MAX_SELECT} ứng viên.", 422)
    now, added, restored, skipped, queued = _now(), [], [], [], []
    rubric = _locked_rubric(db, job_id)
    for pc_id in ids:
        pc = db.get(PoolCandidate, pc_id)
        ver = pool.latest_version(db, pc_id) if pc is not None else None
        why = None
        if pc is None:
            why = "Không tìm thấy hồ sơ."
        elif pool.is_inactive(pc):
            why = "Hồ sơ đang bị hạn chế hoặc đã lưu trữ."
        elif ver is None or ver.status != "completed":
            why = "CV chưa xử lý xong."
        m = None if why else db.execute(select(CandidateJobMatch).where(
            CandidateJobMatch.pool_candidate_id == pc_id, CandidateJobMatch.job_id == job_id)).scalar_one_or_none()
        if m is not None and m.status != "removed":
            why = "Đã có trong vị trí."
        if why:
            skipped.append({"pool_candidate_id": pc_id, "candidate_code": pool.code(pc_id), "reason": why})
            continue
        if m is None:
            m = CandidateJobMatch(pool_candidate_id=pc_id, job_id=job_id, origin="hr_selected", status="queued", quotes=[])
            db.add(m)
        m.selection_source, m.selected_by, m.selected_at, m.error = "hr_selected", role.value, now, None
        if m.evaluation_id and m.cv_version_id == ver.id and rubric is not None and m.rubric_id == rubric.id:
            m.status = "evaluated"  # added back, same CV and rubric: the earlier result is still valid (no AI call)
            restored.append(pc_id)
        else:
            m.status = "queued"
            queued.append(m)
        added.append(pc_id)
    db.flush()
    if added:
        log_action(db, role.value, "candidates_selected", job_id, "job", str(job_id),
                   f"HR thêm {len(added)} ứng viên từ Candidate Pool vào vị trí #{job_id}: "
                   + ", ".join(pool.code(i) for i in added))
    db.commit()
    for m in queued:  # one event per candidate: progress, retry and logs per CV
        orchestrator.emit(db, "candidate_selected_for_job", "match", m.id,
                          {"job_id": job_id, "pool_candidate_id": m.pool_candidate_id, "role": role.value},
                          key=f"candidate_selected_for_job:{m.id}:{uuid.uuid4().hex[:6]}")
    return {"added": len(added), "queued": len(queued), "reused": len(restored), "skipped": skipped}


def remove_from_job(db: Session, job_id: int, pc_id: int, role: Role) -> CandidateJobMatch:
    """Takes the candidate off this position. The profile stays in the pool; results are kept for history."""
    m = db.execute(select(CandidateJobMatch).where(CandidateJobMatch.pool_candidate_id == pc_id,
                                                   CandidateJobMatch.job_id == job_id)
                   .with_for_update()).scalar_one_or_none()
    if m is None or m.status == "removed":
        raise AppError("match_not_found", "Ứng viên không có trong vị trí này.", 404)
    if m.status in ("matching", "evaluating"):
        raise AppError("match_busy", "Agent đang xử lý ứng viên này. Chờ xong rồi bỏ khỏi vị trí.", 409)
    m.status, m.error = "removed", None
    log_action(db, role.value, "candidate_removed_from_job", job_id, "match", str(m.id),
               f"HR bỏ {pool.code(pc_id)} khỏi vị trí #{job_id} (hồ sơ vẫn ở Candidate Pool).")
    db.commit()
    return m


def request_reevaluation(db: Session, job_id: int, match_ids: list[int], role: Role) -> dict:
    """Selective re-evaluation: only the matches HR picked (e.g. the stale ones after a CV or rubric change)."""
    sent, skipped = 0, []
    for mid in dict.fromkeys(match_ids):
        m = db.get(CandidateJobMatch, mid)
        if m is None or m.job_id != job_id:
            skipped.append({"match_id": mid, "reason": "Không thuộc vị trí này."})
            continue
        try:
            request_evaluation(db, mid, role)
            sent += 1
        except AppError as exc:
            db.rollback()
            skipped.append({"match_id": mid, "candidate_code": pool.code(m.pool_candidate_id), "reason": exc.message})
    return {"requested": sent, "skipped": skipped}


# ---------------------------------------------------------------- HR actions on matches
def request_evaluation(db: Session, match_id: int, role: Role) -> CandidateJobMatch:
    m = db.get(CandidateJobMatch, match_id)
    if m is None or m.status == "removed":
        raise AppError("match_not_found", "Không tìm thấy cặp ứng viên – vị trí.", 404)
    if m.status in ("matching", "evaluating", "evaluation_pending"):
        raise AppError("match_busy", "Agent đang xử lý ứng viên này.", 409)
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
    """Matching again, only on the positions HR already selected this candidate for."""
    pool.ensure_active(pool.get_candidate(db, pc_id), "matching")
    if not selected_jobs(db, pc_id):
        raise AppError("not_selected", "Ứng viên chưa được thêm vào vị trí nào. Thêm từ trang vị trí, tab “Ứng viên”.", 409)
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


def matching_status(m: CandidateJobMatch) -> str:
    if m.status in ("removed", "queued", "matching", "not_matched", "needs_hr_review", "stale"):
        return m.status
    if m.status == "error" and m.fit is None and not m.evaluation_id:
        return "error"
    return "matched"


def evaluation_status(m: CandidateJobMatch) -> str:
    return {"evaluated": "evaluated", "evaluating": "evaluating", "evaluation_pending": "pending",
            "stale": "stale" if m.evaluation_id else "not_started"}.get(
        m.status, "error" if m.status == "error" and (m.fit is not None or m.evaluation_id) else "not_started")


def serialize(db: Session, m: CandidateJobMatch, role: Role) -> dict:
    """The Hiring Manager sees the candidate code, the matching and the evaluation; name, contact state and the
    personal attributes of the special-requirement check stay with HR."""
    hr = role == Role.hr
    job = db.get(Job, m.job_id)
    rubric = db.get(Rubric, m.rubric_id) if m.rubric_id else None
    ver = db.get(CandidateDocumentVersion, m.cv_version_id) if m.cv_version_id else None
    ident = db.get(PoolIdentity, m.pool_candidate_id)
    contact = pool._contact_status(db, m.pool_candidate_id, m.job_id)
    return {
        "id": m.id, "pool_candidate_id": m.pool_candidate_id, "candidate_code": pool.code(m.pool_candidate_id),
        "candidate_name": ident.full_name if ident and hr else None, "job_id": m.job_id,
        "job_title": routing._title(db, job) if job else None, "job_status": job.status if job else None,
        "status": m.status, "status_label": MATCH_STATUS_VI.get(m.status, m.status),
        "origin": m.origin, "origin_label": ORIGIN_VI.get(m.origin, m.origin),
        "fit": m.fit, "fit_label": FIT_VI.get(m.fit) if m.fit else None,
        "similarity": m.similarity,
        "reason": m.reason if hr or (m.special_check or {}).get("result") != "fail" else "Không đạt yêu cầu đặc thù HR khai báo.",
        "quotes": m.quotes or [],
        "cv_version": ver.version if ver else None, "cv_version_id": m.cv_version_id,
        "rubric_id": m.rubric_id, "rubric_version": rubric.version if rubric else None,
        "run_id": m.run_id, "evaluation": _evaluation(db, m.evaluation_id), "error": m.error,
        "special_check": clean_check(m.special_check) if hr else None,
        "selection_source": m.selection_source, "selection_label": SELECTION_VI.get(m.selection_source or "", None),
        "selected_by": m.selected_by, "selected_at": m.selected_at,
        "matching_status": matching_status(m), "matching_status_label": MATCHING_STATUS_VI[matching_status(m)],
        "evaluation_status": evaluation_status(m), "evaluation_status_label": EVALUATION_STATUS_VI[evaluation_status(m)],
        "contact": contact if hr else None, "updated_at": m.updated_at, "created_at": m.created_at,
    }


def list_matches(db: Session, role: Role, job_id: int | None = None, status: str | None = None,
                 pc_id: int | None = None, include_removed: bool = False) -> list[dict]:
    stmt = select(CandidateJobMatch).order_by(CandidateJobMatch.updated_at.desc())
    if not include_removed and status != "removed":
        stmt = stmt.where(CandidateJobMatch.status != "removed")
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
