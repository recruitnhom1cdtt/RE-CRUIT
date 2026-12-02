"""Routing a CV to open positions (used by the intake agent): ranking, multi-position decision, checks."""

from app.schemas.cv import CVSegment
from app.services import routing
from tests.fakes import FakeLLM

SEGS = [CVSegment(segment_id="p1-b1", page=1, text="Đồ án: viết User Story và vẽ BPMN cho quy trình nghỉ phép."),
        CVSegment(segment_id="p1-b2", page=1, text="Kỹ năng: SQL, Excel, Power BI.")]
SHORT = [{"job_id": 7, "rubric_id": 70, "title": "BA", "profile": "BA"},
         {"job_id": 9, "rubric_id": 90, "title": "Data", "profile": "Data"}]


class FakeEmbedder:
    def __init__(self, vectors=None, fail=False):
        self.vectors, self.fail, self.calls = vectors, fail, []

    def embed(self, texts):
        self.calls.append(texts)
        if self.fail:
            raise RuntimeError("quota")
        return [self.vectors[t] for t in texts]


def test_ranking_uses_cosine_similarity_and_caches_position_vectors():
    routing._profile_vectors.clear()
    pos = [{"job_id": 1, "profile": "a"}, {"job_id": 2, "profile": "b"}]
    emb = FakeEmbedder({"a": [0, 1], "b": [1, 0], "cv": [0.9, 0.1]})
    ranked, method, vec = routing.rank_positions("cv", pos, emb)
    assert method == "embedding" and [r["job_id"] for r in ranked] == [2, 1] and vec == [0.9, 0.1]
    ranked, _, _ = routing.rank_positions("ignored", pos, emb, cv_vec=[0.1, 0.9])  # stored CV vector: no CV call
    assert [r["job_id"] for r in ranked] == [1, 2]
    assert emb.calls == [["a", "b"], ["cv"]]  # position vectors embedded once


def test_ranking_falls_back_to_keywords_when_embedding_fails():
    pos = [{"job_id": 1, "profile": "Kế toán thuế, hóa đơn"}, {"job_id": 2, "profile": "Business Analyst: User Story, BPMN, SQL"}]
    ranked, method, vec = routing.rank_positions("Viết User Story, vẽ BPMN, SQL cơ bản", pos, FakeEmbedder(fail=True))
    assert method == "keyword" and ranked[0]["job_id"] == 2 and vec is None


def _decide(matches):
    return routing.decide(FakeLLM({"RouteDecision": [{"matches": matches, "summary": "BA mới tốt nghiệp"}]}), SEGS, SHORT)


def test_several_positions_kept_with_verified_quotes_only():
    out = _decide([
        {"job_id": 9, "fit": "partial", "reason": "Có SQL.", "quotes": [{"segment_id": "p1-b2", "quote": "SQL, Excel, Power BI"}]},
        {"job_id": 7, "fit": "good", "reason": "Có đồ án BA.",
         "quotes": [{"segment_id": "p1-b1", "quote": "viết User Story và vẽ BPMN"},
                    {"segment_id": "p1-b2", "quote": "5 năm kinh nghiệm Python"}]},
    ])
    assert [m["job_id"] for m in out["matches"]] == [7, 9]  # good first
    assert out["matches"][0]["rubric_id"] == 70
    assert [q["quote"] for q in out["matches"][0]["quotes"]] == ["viết User Story và vẽ BPMN"]
    assert any("không tìm thấy" in n for n in out["notes"])


def test_good_fit_without_verified_quote_is_lowered():
    out = _decide([{"job_id": 9, "fit": "good", "reason": "x", "quotes": [{"quote": "bịa ra"}]}])
    assert out["matches"][0]["fit"] == "partial" and out["matches"][0]["quotes"] == []


def test_position_outside_shortlist_is_rejected():
    out = _decide([{"job_id": 123, "fit": "good", "reason": "x", "quotes": []}])
    assert out["matches"] == [] and any("123" in n for n in out["notes"])
