"""Wires the real Agent nodes into the LangGraph workflow (Tracker F27)."""

import uuid
from dataclasses import asdict

from sqlalchemy.orm import Session

from app import tools
from app.agents.graph import WorkflowDeps, build_graph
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


def run_job_analysis(db: Session, job_id: int, llm: StructuredLLM | None = None) -> dict:
    """Runs Agent 1 up to the HITL interrupt. Returns the new draft rubric id and thread id."""
    job = db.get(Job, job_id)
    if job is None:
        raise AppError("job_not_found", "Không tìm thấy JD.", 404)
    try:
        llm = llm or get_llm()
        graph = build_graph(_agent1_deps(db, llm))
        thread_id = f"job-{job_id}-{uuid.uuid4().hex[:8]}"
        config = {"configurable": {"thread_id": thread_id}}
        graph.invoke({"job_id": job_id, "jd_text": job.raw_text}, config)
    except LLMError as exc:
        db.rollback()
        raise AppError(exc.code, str(exc), 502) from exc
    state = graph.get_state(config)
    if state.next != ("await_rubric_approval",):
        raise AppError("workflow_error", "Workflow không dừng ở bước chờ phê duyệt rubric.", 500)
    return {"rubric_id": state.values["rubric_id"], "thread_id": thread_id,
            "llm_calls": len(state.values.get("llm_calls", []))}
