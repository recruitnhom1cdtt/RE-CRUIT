"""RE:CRUIT LangGraph workflow — walking skeleton (Tracker F27; IMPLEMENTATION_PLAN §4.1).

One StateGraph hosts all four Agents as node groups:

    route_entry ─┬─(no rubric yet)→ job_analysis → propose_rubric → validate_rubric → await_rubric_approval (HITL interrupt)
                 │                                                                         │
                 └─(rubric_id given)───────────────────────────────────────────────────────┴→ screening_gate
    screening_gate ─(not approved_locked)→ END
                   └─(locked)→ fan-out per CV (Send) → cv_branch → copilot → END

Business logic is injected through `WorkflowDeps` so each phase can replace a stub with the
real Agent node without touching the topology. `screening_gate` ALWAYS re-reads the rubric
status from the database (PROJECT_CONTEXT §7.9: the block must live in backend/workflow,
not only in the UI).
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send, interrupt

from app.agents.state import CandidateResult, CVBranchState, WorkflowState
from app.schemas.common import ParseStatus, RubricStatus

RUBRIC_NOT_LOCKED = "rubric_not_locked"


def _not_implemented(name: str) -> Callable[..., Any]:
    def _fn(*_: Any, **__: Any) -> Any:
        raise NotImplementedError(f"Workflow node '{name}' is not implemented yet")

    return _fn


@dataclass
class WorkflowDeps:
    # Agent 1
    analyze_jd: Callable[[WorkflowState], dict] = field(default_factory=lambda: _not_implemented("analyze_jd"))
    propose_rubric: Callable[[WorkflowState], dict] = field(default_factory=lambda: _not_implemented("propose_rubric"))
    validate_rubric: Callable[[WorkflowState], dict] = field(default_factory=lambda: _not_implemented("validate_rubric"))
    # Reads rubric status from PostgreSQL — the source of truth for HITL.
    get_rubric_status: Callable[[int], str | None] = field(default_factory=lambda: _not_implemented("get_rubric_status"))
    # Agent 2: returns at least {"candidate_id", "parse_status", "parse_warnings"}
    parse_cv: Callable[[CVBranchState], CandidateResult] = field(default_factory=lambda: _not_implemented("parse_cv"))
    # Agent 3: screening + evidence validation + Python scoring for one parsed CV
    screen_cv: Callable[[CVBranchState, CandidateResult], CandidateResult] = field(
        default_factory=lambda: _not_implemented("screen_cv")
    )
    # Agent 4
    build_copilot: Callable[[WorkflowState], dict] = field(default_factory=lambda: _not_implemented("build_copilot"))


def build_graph(deps: WorkflowDeps, checkpointer: Any | None = None):
    g = StateGraph(WorkflowState)

    # ---- Agent 1: JD -> rubric draft -> HITL ---------------------------------------
    g.add_node("job_analysis", lambda s: deps.analyze_jd(s))
    g.add_node("propose_rubric", lambda s: deps.propose_rubric(s))
    g.add_node("validate_rubric", lambda s: deps.validate_rubric(s))

    def await_rubric_approval(state: WorkflowState) -> dict:
        # Pauses the graph until HR reviews and the Hiring Manager approves & locks.
        # The resume payload is ignored on purpose: screening_gate re-checks the DB.
        interrupt({"waiting_for": "rubric_approved_locked", "rubric_id": state.get("rubric_id")})
        return {}

    g.add_node("await_rubric_approval", await_rubric_approval)

    # ---- Gate ------------------------------------------------------------------------
    def screening_gate(state: WorkflowState) -> dict:
        rubric_id = state.get("rubric_id")
        status = deps.get_rubric_status(rubric_id) if rubric_id is not None else None
        if status != RubricStatus.approved_locked.value:
            return {"rubric_status": status, "stop_reason": RUBRIC_NOT_LOCKED}
        return {"rubric_status": status, "stop_reason": None}

    g.add_node("screening_gate", screening_gate)

    # ---- Agent 2 + 3: one branch per CV ---------------------------------------------
    def cv_branch(branch: CVBranchState) -> dict:
        try:
            parsed = deps.parse_cv(branch)
        except Exception as exc:  # a broken CV must not crash the whole run
            parsed = CandidateResult(
                candidate_id=branch["cv"].get("candidate_id") or "",
                parse_status=ParseStatus.parse_failed.value,
                parse_warnings=[],
                error=f"{type(exc).__name__}",
            )
        # Conditional edge on parse status: only `parsed` goes on to screening/scoring.
        if parsed.get("parse_status") != ParseStatus.parsed.value:
            parsed.setdefault("score", None)
            return {"candidates": [parsed]}
        try:
            result = deps.screen_cv(branch, parsed)
        except Exception as exc:
            result = {**parsed, "score": None, "error": f"screening_failed:{type(exc).__name__}"}
        return {"candidates": [result]}

    g.add_node("cv_branch", cv_branch)

    # ---- Agent 4 ---------------------------------------------------------------------
    g.add_node("copilot", lambda s: deps.build_copilot(s))

    # ---- Edges -----------------------------------------------------------------------
    def route_entry(state: WorkflowState) -> str:
        return "screening_gate" if state.get("rubric_id") is not None else "job_analysis"

    g.add_conditional_edges(START, route_entry, ["job_analysis", "screening_gate"])
    g.add_edge("job_analysis", "propose_rubric")
    g.add_edge("propose_rubric", "validate_rubric")
    g.add_edge("validate_rubric", "await_rubric_approval")
    g.add_edge("await_rubric_approval", "screening_gate")

    def fan_out(state: WorkflowState):
        if state.get("stop_reason"):
            return END
        cvs = state.get("cv_inputs") or []
        if not cvs:  # e.g. Agent 1 thread resumed after approval: nothing to screen yet
            return END
        return [Send("cv_branch", {"rubric_id": state["rubric_id"], "run_id": state.get("run_id"), "cv": cv}) for cv in cvs]

    g.add_conditional_edges("screening_gate", fan_out, ["cv_branch", "copilot", END])
    g.add_edge("cv_branch", "copilot")
    g.add_edge("copilot", END)

    # Caller passes the PostgresSaver (F28) via app.core.checkpoint; MemorySaver is the fallback.
    return g.compile(checkpointer=checkpointer or MemorySaver())
