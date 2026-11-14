"""F36: self-consistency metrics (pure function, no LLM)."""

import importlib.util
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location(
    "self_consistency", Path(__file__).resolve().parents[2] / "evals" / "self_consistency.py")
sc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sc)


def _cv(label, statuses, score):
    return {"label": label, "statuses": dict(zip(["C01", "C02", "C03"], statuses)), "score": score}


def test_identical_runs_are_fully_consistent():
    run = {"h1": _cv("JD_001/CV_001", ["supported", "partial", "missing"], 70.0)}
    r = sc.consistency([run, run, run])
    assert r["unanimous_rate"] == 1.0 and r["mean_modal_agreement"] == 1.0
    assert r["max_score_range"] == 0 and r["flip_types"] == {}


def test_flips_and_score_spread():
    runs = [
        {"h1": _cv("A", ["supported", "partial", "missing"], 70.0), "h2": _cv("B", ["missing"] * 3, 0.0)},
        {"h1": _cv("A", ["supported", "supported", "missing"], 85.0), "h2": _cv("B", ["missing"] * 3, 0.0)},
        {"h1": _cv("A", ["supported", "partial", "missing"], 70.0), "h2": _cv("B", ["missing"] * 3, None)},
    ]
    r = sc.consistency(runs)
    assert r["cvs_compared"] == 1 and r["cvs_skipped"] == 1  # B not scored in run 3
    assert r["criteria_compared"] == 3
    assert r["unanimous_rate"] == round(2 / 3, 3)
    assert r["mean_modal_agreement"] == round((1 + 2 / 3 + 1) / 3, 3)
    assert r["max_score_range"] == 15.0
    assert r["flip_types"] == {"partial ↔ supported": 1}
    assert r["per_cv"][0]["flips"] == [{"criterion_id": "C02", "statuses": ["partial", "supported", "partial"]}]
    md = sc.render_markdown(r, [1, 2, 3], 1, {"gemini-x"})
    assert "C02: partial → supported → partial" in md and "không phải độ chính xác" in md.lower()


def test_needs_two_runs():
    with pytest.raises(ValueError):
        sc.consistency([{}])
