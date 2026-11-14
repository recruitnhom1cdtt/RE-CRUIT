"""Walking-skeleton tests for the LangGraph topology (F27): HITL gate, per-CV isolation,
conditional edge on parse status. Business nodes are fakes here."""

import uuid

from langgraph.types import Command

from app.agents.graph import RUBRIC_NOT_LOCKED, WorkflowDeps, build_graph


def _deps(rubric_status: dict[int, str], parse_map: dict[str, str], calls: dict) -> WorkflowDeps:
    def parse_cv(branch):
        path = branch["cv"]["file_path"]
        if path == "boom.pdf":
            raise RuntimeError("corrupt")
        return {"candidate_id": f"CAND-{path[:3]}", "parse_status": parse_map[path], "parse_warnings": []}

    def screen_cv(branch, parsed):
        calls.setdefault("screened", []).append(parsed["candidate_id"])
        return {**parsed, "score": {"total_score": 50.0}}

    def copilot(state):
        calls["copilot_candidates"] = [c["candidate_id"] for c in state.get("candidates", [])]
        return {"comparison": []}

    return WorkflowDeps(
        analyze_jd=lambda s: {},
        propose_rubric=lambda s: {"rubric_id": 7},
        validate_rubric=lambda s: {},
        get_rubric_status=lambda rid: rubric_status.get(rid),
        parse_cv=parse_cv,
        screen_cv=screen_cv,
        build_copilot=copilot,
    )


def _cfg():
    return {"configurable": {"thread_id": str(uuid.uuid4())}}


def test_screening_blocked_when_rubric_not_locked():
    calls: dict = {}
    graph = build_graph(_deps({1: "hr_reviewed"}, {"001.pdf": "parsed"}, calls))
    out = graph.invoke({"job_id": 1, "rubric_id": 1, "cv_inputs": [{"file_path": "001.pdf", "file_type": "pdf"}]}, _cfg())
    assert out["stop_reason"] == RUBRIC_NOT_LOCKED
    assert "screened" not in calls and "copilot_candidates" not in calls


def test_hitl_interrupt_then_gate_rechecks_db():
    calls: dict = {}
    status = {7: "draft"}
    graph = build_graph(_deps(status, {"001.pdf": "parsed"}, calls))
    cfg = _cfg()
    graph.invoke({"job_id": 1, "cv_inputs": [{"file_path": "001.pdf", "file_type": "pdf"}]}, cfg)
    assert graph.get_state(cfg).next == ("await_rubric_approval",)

    # Resuming while the DB still says draft must NOT screen, even if the caller claims approval.
    out = graph.invoke(Command(resume={"approved": True}), cfg)
    assert out["stop_reason"] == RUBRIC_NOT_LOCKED
    assert "screened" not in calls

    # After the Hiring Manager locks the rubric, a new run proceeds.
    status[7] = "approved_locked"
    out = build_graph(_deps(status, {"001.pdf": "parsed"}, calls)).invoke(
        {"job_id": 1, "rubric_id": 7, "cv_inputs": [{"file_path": "001.pdf", "file_type": "pdf"}]}, _cfg()
    )
    assert out["stop_reason"] is None
    assert calls["screened"] == ["CAND-001"]


def test_only_parsed_cvs_are_screened_and_one_bad_cv_does_not_crash_run():
    calls: dict = {}
    parse_map = {"001.pdf": "parsed", "002.pdf": "needs_ocr", "003.pdf": "unreadable_file", "004.pdf": "parsed"}
    graph = build_graph(_deps({1: "approved_locked"}, parse_map, calls))
    cvs = [{"file_path": p, "file_type": "pdf"} for p in [*parse_map, "boom.pdf"]]
    out = graph.invoke({"job_id": 1, "rubric_id": 1, "cv_inputs": cvs}, _cfg())

    by_status = {c["parse_status"] for c in out["candidates"]}
    assert len(out["candidates"]) == 5
    assert sorted(calls["screened"]) == ["CAND-001", "CAND-004"]
    assert {"needs_ocr", "unreadable_file", "parse_failed"} <= by_status
    assert all(c["score"] is None for c in out["candidates"] if c["parse_status"] != "parsed")
    assert len(calls["copilot_candidates"]) == 5
