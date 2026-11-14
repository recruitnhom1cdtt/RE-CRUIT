"""F35 eval metric computation on a hand-made TEST FIXTURE (not benchmark data, not ground truth)."""

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location("run_eval", Path(__file__).resolve().parents[2] / "evals" / "run_eval.py")
run_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_eval)
CaseResult, CriterionResult = run_eval.CaseResult, run_eval.CriterionResult


def _case():
    return CaseResult("T01", "CAND-900", [
        CriterionResult("C01", "supported", "supported", 50, "must_have",
                        [{"quote": "Viết 18 User Story", "quote_exists": True, "support_correct": True}], ["viết 18 user story"]),
        CriterionResult("C02", "insufficient_information", "partial", 30, "must_have",
                        [{"quote": "Excel cơ bản", "quote_exists": True, "support_correct": True}], []),
        CriterionResult("C03", "missing", "missing", 20, "should_have",
                        [{"quote": "bịa", "quote_exists": False, "support_correct": None}], []),
    ], predicted_score=65.0)


def test_metrics_reported_separately():
    r = run_eval.evaluate([_case()])
    assert r["status_agreement"] == {"agree": 2, "total": 3}
    assert r["quote_existence"] == {"exist": 2, "total": 3}
    sc = r["support_correctness"]
    assert sc["accepted_evidence"] == 2 and sc["human_label_agrees_criterion_met"] == 1 and sc["overlaps_human_quote"] == 1
    assert r["per_case"][0]["expected_score"] == 50.0 and r["score_abs_diff"]["mean"] == 15.0
    assert r["confusion"]["insufficient_information->partial"] == 1
    assert r["small_sample_warning"] is True


def test_markdown_has_caveat_and_case_analysis():
    md = run_eval.render_markdown(run_eval.evaluate([_case()]), {"run_id": 1, "generated_at": "x"})
    assert "Mẫu nhỏ" in md and "T01" in md and "C02" in md
