"""F05/F22 RAG: draft-gate on ingestion, semantic retrieval, keyword fallback (fake embedder, test DB)."""

import hashlib
import json
import re

import pytest
from sqlalchemy import delete
from sqlalchemy.orm import sessionmaker

from app import tools
from app.db.models import KnowledgeItem
from app.rag import knowledge
from tests.conftest import DATA

DIM = 768


class FakeEmbedder:
    """Deterministic bag-of-words hashing embedder (test only)."""

    def __init__(self, fail=False):
        self.fail = fail

    def embed(self, texts):
        if self.fail:
            raise RuntimeError("quota")
        out = []
        for t in texts:
            v = [0.0] * DIM
            for w in re.findall(r"\w+", t.lower()):
                v[int(hashlib.md5(w.encode()).hexdigest(), 16) % DIM] += 1.0
            out.append(v if any(v) else [1e-6] * DIM)
        return out


@pytest.fixture
def kb(test_engine):
    Session = sessionmaker(bind=test_engine, expire_on_commit=False)
    knowledge.configure(embedder=FakeEmbedder(), session_factory=Session)
    with Session() as db:
        db.execute(delete(KnowledgeItem)); db.commit()
    yield Session
    with Session() as db:
        db.execute(delete(KnowledgeItem)); db.commit()
    knowledge.configure()


def test_draft_files_are_refused_without_override(kb, tmp_path):
    doc = json.loads((DATA / "knowledge_base" / "skill_dictionary.json").read_text(encoding="utf-8"))
    doc["status"] = "draft_ai_pending_team_review"
    draft = tmp_path / "skill_dictionary.json"
    draft.write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
    with kb() as db:
        with pytest.raises(PermissionError):
            knowledge.ingest_file(db, draft, FakeEmbedder())


def test_all_three_sources_are_valid_and_cover_competencies():
    docs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (DATA / "knowledge_base").glob("*.json")}
    assert set(docs) == {"skill_dictionary", "competency_framework", "interview_question_bank"}
    comps = {c["key"] for c in docs["competency_framework"]["items"]}
    assert all(s["competency"] in comps for s in docs["skill_dictionary"]["items"])
    assert all(q["competency"] in comps for q in docs["interview_question_bank"]["items"])
    from app.services.question_guardrail import check_question
    from app.schemas.common import RequirementStatus as S
    for q in docs["interview_question_bank"]["items"]:  # bank itself must pass the output guardrail
        assert check_question(q["question"], "C01", {"C01": S.partial})[0], q["key"]


def test_semantic_retrieval_and_source_filter(kb):
    with kb() as db:
        for f in sorted((DATA / "knowledge_base").glob("*.json")):
            knowledge.ingest_file(db, f, FakeEmbedder(), allow_draft=True)
    hits = tools.call("retrieve_knowledge", query="truy vấn SQL JOIN GROUP BY", source="skill_dictionary", k=3)
    assert hits[0]["key"] == "SK-SQL" and all(h["source"] == "skill_dictionary" for h in hits)
    qs = tools.call("retrieve_knowledge", query="phân quyền RBAC multi-tenant", source="interview_question_bank", k=2)
    assert qs and qs[0]["key"].startswith("Q-TOOLS")


def test_keyword_fallback_when_embedding_fails(kb):
    with kb() as db:
        knowledge.ingest_file(db, DATA / "knowledge_base" / "skill_dictionary.json", FakeEmbedder(), allow_draft=True)
    knowledge.configure(embedder=FakeEmbedder(fail=True), session_factory=kb)
    hits = tools.call("retrieve_knowledge", query="Figma wireframe", source="skill_dictionary", k=3)
    assert any(h["key"] == "SK-FIGMA" for h in hits) and hits[0]["score"] is None


def test_empty_knowledge_base_returns_nothing(kb):
    assert tools.call("retrieve_knowledge", query="SQL", k=3) == []
