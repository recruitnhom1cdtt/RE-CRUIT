"""Interview-stage AI: points to clarify (quote-validated against the CV) and answer evaluation
(redacted notes, quotes validated against the notes, rating suggested by Python, final rating human)."""

from sqlalchemy import text

from app.services.interview_ai import split_signals, suggested_rating
from tests.conftest import DATA
from tests.test_decisions_and_retry import _run
from tests.test_runs_api import HM, HR, env  # noqa: F401  (fixture re-export)

CV1 = DATA / "cv_samples" / "JD_001" / "CV_001.pdf"


def _setup(client):
    run_id, _ = _run(client, CV1)
    cid = client.get(f"/api/runs/{run_id}", headers=HR).json()["candidates"][0]["candidate_id"]
    seg = client.get(f"/api/runs/{run_id}/candidates/{cid}", headers=HR).json()["segments"]
    real = next(s for s in seg if len(s["text"]) > 40)
    return run_id, cid, real


def test_split_signals_is_deterministic():
    assert split_signals("Nêu bối cảnh cụ thể; vai trò của chính ứng viên; kết quả đo được") == [
        "Nêu bối cảnh cụ thể", "Vai trò của chính ứng viên", "Kết quả đo được"]
    # commas inside parentheses do not split a signal
    s = split_signals("Ví dụ áp dụng nguyên lý kế toán (định khoản, sơ đồ tài khoản), và cách cấu hình trên hệ thống")
    assert s == ["Ví dụ áp dụng nguyên lý kế toán (định khoản, sơ đồ tài khoản)", "Cách cấu hình trên hệ thống"]
    assert split_signals(None) and len(split_signals("a; " * 12 + "dấu hiệu cuối cùng")) <= 5


def test_suggested_rating_is_python():
    assert [suggested_rating(m, 4) for m in range(5)] == [1, 2, 3, 4, 5]
    assert suggested_rating(0, 0) is None


def test_clarifications_keep_only_verified_and_safe_items(env):  # noqa: F811
    client, llm, _ = env
    run_id, cid, real = _setup(client)
    quote = real["text"][:60]
    llm.responses["LLMClarificationsOut"] = [{"items": [
        {"issue_type": "role_unclear", "description": "Không rõ phần việc của ứng viên trong dự án nhóm.",
         "quotes": [{"segment_id": real["segment_id"], "quote": quote}],
         "question": "Trong dự án này, phần việc nào do chính bạn thực hiện và kết quả ra sao?",
         "look_for": "Nêu rõ phần việc của bản thân; có sản phẩm cụ thể"},
        {"issue_type": "unsupported_claim", "description": "Tự nhận thành thạo SQL.",
         "quotes": [{"segment_id": "p9-b9", "quote": "Câu này không hề có trong CV của ứng viên"}],
         "question": "Bạn hãy kể về một truy vấn SQL phức tạp nhất bạn từng viết?", "look_for": ""},
        {"issue_type": "timeline", "description": "Khoảng trống giữa hai mốc thời gian.",
         "quotes": [{"segment_id": real["segment_id"], "quote": quote}],
         "question": "Trong giai đoạn đó bạn có dự định sinh con không?", "look_for": ""},
    ]}]
    d = client.post(f"/api/runs/{run_id}/candidates/{cid}/clarifications", headers=HM).json()
    assert [i["issue_type"] for i in d["items"]] == ["role_unclear"]
    assert d["items"][0]["quotes"][0]["quote"] in real["text"]
    reasons = {r["issue_type"]: r["guardrail_reason"] for r in d["rejected"]}
    assert "trích dẫn" in reasons["unsupported_claim"].lower()     # quote not in CV -> dropped
    assert "con cái" in reasons["timeline"]                          # discriminatory question -> blocked
    sent = llm.calls[-1]["documents"][1].content
    assert "[NAME]" in sent or "@" not in sent                        # the AI sees the redacted CV only


def test_answer_evaluation_validates_quotes_and_redacts_notes(env):  # noqa: F811
    client, llm, engine = env
    run_id, cid, _ = _setup(client)
    ident = client.get(f"/api/runs/{run_id}/identities", headers=HR).json()[0]
    with engine.begin() as c:
        qid = c.execute(text(
            "INSERT INTO interview_questions (run_id, candidate_id, criterion_id, question, purpose, look_for, guardrail_passed) "
            "VALUES (:r, :c, 'C01', 'Hãy kể về một tài liệu đặc tả bạn đã viết.', 'x', "
            "'Bối cảnh dự án cụ thể; phần việc của chính ứng viên; kết quả đo được', true) RETURNING id"),
            {"r": run_id, "c": cid}).scalar()
    name = ident["full_name"] or "Nguyễn Văn A"
    notes = (f"{name} kể đồ án quản lý nghỉ phép cho 50 nhân viên. Em tự viết 12 user story và vẽ BPMN. "
             f"Liên hệ 0912 345 678.")
    llm.responses["LLMEvaluationOut"] = [{"signals": [
        {"index": 0, "met": True, "quote": "đồ án quản lý nghỉ phép cho 50 nhân viên", "reason": "Có bối cảnh"},
        {"index": 1, "met": True, "quote": "Em tự viết 12 user story", "reason": "Có phần việc riêng"},
        {"index": 2, "met": True, "quote": "giảm 30% thời gian duyệt đơn", "reason": "Bịa kết quả"},
    ], "follow_up": "Kết quả của tài liệu đó được đo bằng cách nào?"}]
    a = client.post(f"/api/runs/{run_id}/candidates/{cid}/answers", headers=HR,
                    json={"target_type": "question", "target_id": qid, "notes": notes}).json()
    assert [s["met"] for s in a["signals"]] == [True, True, False]          # invented quote -> not met
    assert a["suggested_rating"] == 1 + round(4 * 2 / 3)                     # Python: 2 of 3 signals
    assert a["human_rating"] is None and a["follow_up"]
    assert "0912" not in a["notes"] and (not ident["full_name"] or ident["full_name"] not in a["notes"])
    sent = llm.calls[-1]["documents"][1].content
    assert "0912" not in sent and "[PHONE]" in sent                          # redacted before the AI

    r = client.put(f"/api/runs/{run_id}/candidates/{cid}/answers/{a['id']}/rating", headers=HM, json={"rating": 4}).json()
    assert r["human_rating"] == 4 and r["rated_by_role"] == "hiring_manager"
    assert client.put(f"/api/runs/{run_id}/candidates/{cid}/answers/{a['id']}/rating", headers=HM,
                      json={"rating": 7}).status_code == 422
    s = client.get(f"/api/runs/{run_id}/candidates/{cid}/answers", headers=HR).json()["summary"]
    assert s == {"rated": 1, "average": 4.0}
    too_short = client.post(f"/api/runs/{run_id}/candidates/{cid}/answers", headers=HR,
                            json={"target_type": "question", "target_id": qid, "notes": "ngắn"})
    assert too_short.status_code == 422
