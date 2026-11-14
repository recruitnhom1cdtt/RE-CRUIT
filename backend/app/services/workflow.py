"""Wires the real Agent nodes into the LangGraph workflow (Tracker F27)."""

import uuid
from dataclasses import asdict

from sqlalchemy.orm import Session

from app import tools
from langgraph.types import Command

from app.agents.graph import WorkflowDeps, build_graph
from app.core import tracing
from app.core.checkpoint import checkpointer
from app.agents.nodes import job_analysis
from app.agents.nodes.job_analysis import RubricProposal
from app.core.errors import AppError
from app.db.models import JDAnalysisRecord, Job
from app.schemas.jd import JDAnalysis
from app.services import rubrics
from app.services.llm import LLMError, StructuredLLM, get_llm


def _agent1_deps(db: Session, llm: StructuredLLM) -> WorkflowDeps:
    def analyze(state):
        analysis, meta = job_analysis.analyze_jd(llm, state["jd_text"])
        db.add(JDAnalysisRecord(job_id=state["job_id"], analysis=analysis.model_dump(),
                                model=meta.model, prompt_version=f"{meta.prompt_name}_{meta.prompt_version}"))
        db.flush()
        return {"jd_analysis": analysis.model_dump(), "llm_calls": [asdict(meta)]}

    def propose(state):
        analysis = JDAnalysis(**state["jd_analysis"])
        query = " ".join(analysis.skills + analysis.responsibilities + analysis.domain_knowledge)[:1500]
        hits = tools.call_optional("retrieve_knowledge", [], query=query or analysis.title, k=12)
        knowledge = [f"[{h['source']}:{h['key']}] {h['content']}" for h in hits] or None
        proposal, metas = job_analysis.propose_rubric(llm, state["jd_text"], analysis, knowledge=knowledge)
        return {"rubric_proposal": proposal.model_dump(mode="json"), "llm_calls": [asdict(m) for m in metas]}

    def validate_and_persist(state):
        # RubricProposal re-validation = Python schema/structure check before anything is stored.
        proposal = RubricProposal.model_validate(state["rubric_proposal"])
        rubric = rubrics.create_from_proposal(db, state["job_id"], proposal)
        db.commit()  # persist BEFORE the HITL interrupt
        return {"rubric_id": rubric.id}

    return WorkflowDeps(
        analyze_jd=analyze,
        propose_rubric=propose,
        validate_rubric=validate_and_persist,
        get_rubric_status=lambda rid: rubrics.get_rubric_status(db, rid),
    )


def _db_url(db: Session) -> str:
    return db.get_bind().url.render_as_string(hide_password=False)


def run_job_analysis(db: Session, job_id: int, llm: StructuredLLM | None = None) -> dict:
    """Runs Agent 1 up to the HITL interrupt. With the Postgres checkpointer (F28) the paused
    thread is persisted; its id is stored on the rubric so it can be resumed after approval."""
    job = db.get(Job, job_id)
    if job is None:
        raise AppError("job_not_found", "Không tìm thấy JD.", 404)
    thread_id = f"job-{job_id}-{uuid.uuid4().hex[:8]}"
    config = {"configurable": {"thread_id": thread_id}}
    try:
        llm = llm or get_llm()
        with checkpointer(_db_url(db)) as cp, tracing.trace(f"agent1-{thread_id}", job_id=job_id, workflow="agent1"):
            graph = build_graph(_agent1_deps(db, llm), cp)
            graph.invoke({"job_id": job_id, "jd_text": job.raw_text}, config)
            state = graph.get_state(config)
    except LLMError as exc:
        db.rollback()
        raise AppError(exc.code, str(exc), 502) from exc
    if state.next != ("await_rubric_approval",):
        raise AppError("workflow_error", "Workflow không dừng ở bước chờ phê duyệt rubric.", 500)
    rubric = rubrics.get_rubric(db, state.values["rubric_id"])
    rubric.workflow_thread_id = thread_id
    db.commit()
    return {"rubric_id": rubric.id, "thread_id": thread_id, "llm_calls": len(state.values.get("llm_calls", []))}


def _paused_graph(db: Session, cp):
    """Graph used only to inspect/resume Agent 1 threads (no LLM calls happen after the interrupt)."""
    deps = WorkflowDeps(get_rubric_status=lambda rid: rubrics.get_rubric_status(db, rid))
    return build_graph(deps, cp)


def workflow_state(db: Session, rubric_id: int) -> dict:
    rubric = rubrics.get_rubric(db, rubric_id)
    if not rubric.workflow_thread_id:
        return {"thread_id": None, "persisted": False, "next": [], "rubric_status": rubric.status.value}
    with checkpointer(_db_url(db)) as cp:
        snap = _paused_graph(db, cp).get_state({"configurable": {"thread_id": rubric.workflow_thread_id}})
    return {"thread_id": rubric.workflow_thread_id, "persisted": bool(snap.values), "next": list(snap.next),
            "rubric_status": rubric.status.value, "gate_result": snap.values.get("rubric_status") if snap.values else None,
            "stop_reason": snap.values.get("stop_reason") if snap.values else None}


def resume_after_approval(db: Session, rubric_id: int) -> dict:
    """Resumes the paused Agent 1 thread after the Hiring Manager locks the rubric. The gate re-reads
    the DB, so resuming can never bypass the approval. Best effort: failures never undo the approval."""
    rubric = rubrics.get_rubric(db, rubric_id)
    if not rubric.workflow_thread_id:
        return {"resumed": False, "reason": "no_thread"}
    if rubric.status.value != "approved_locked":  # keep the thread paused; the gate would stop it anyway
        return {"resumed": False, "reason": "rubric_not_locked"}
    config = {"configurable": {"thread_id": rubric.workflow_thread_id}}
    try:
        with checkpointer(_db_url(db)) as cp:
            graph = _paused_graph(db, cp)
            if graph.get_state(config).next != ("await_rubric_approval",):
                return {"resumed": False, "reason": "not_paused"}
            out = graph.invoke(Command(resume={"rubric_id": rubric_id}), config)
        return {"resumed": True, "gate": out.get("rubric_status"), "stop_reason": out.get("stop_reason")}
    except Exception as exc:  # e.g. thread lost with the in-memory checkpointer after a restart
        return {"resumed": False, "reason": type(exc).__name__}
