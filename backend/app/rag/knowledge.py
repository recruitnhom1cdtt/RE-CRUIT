"""Embedding, ingestion and retrieval for the knowledge base (Tracker F22)."""

import json
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import KnowledgeItem
from app.db.session import SessionLocal
from app.schemas.common import KnowledgeSource

APPROVED = "approved"


class Embedder(Protocol):
    def embed(self, texts: list[str]) -> list[list[float]]: ...


class GeminiEmbedder:
    def __init__(self) -> None:
        s = get_settings()
        if not (s.gemini_api_key and s.gemini_embedding_model):
            raise RuntimeError("GEMINI_EMBEDDING_MODEL / GEMINI_API_KEY not configured")
        from google import genai

        self._s = s
        self._client = genai.Client(api_key=s.gemini_api_key, http_options={"timeout": s.llm_timeout_seconds * 1000})

    def embed(self, texts: list[str]) -> list[list[float]]:
        from google.genai import types

        out = []
        for i in range(0, len(texts), 100):  # API batch limit
            r = self._client.models.embed_content(
                model=self._s.gemini_embedding_model, contents=texts[i:i + 100],
                config=types.EmbedContentConfig(output_dimensionality=self._s.embedding_dim),
            )
            out += [e.values for e in r.embeddings]
        return out


_embedder: Embedder | None = None
_session_factory: Callable[[], Session] = SessionLocal


def get_embedder() -> Embedder:
    global _embedder
    if _embedder is None:
        _embedder = GeminiEmbedder()
    return _embedder


def configure(embedder: Embedder | None = None, session_factory: Callable[[], Session] | None = None) -> None:
    """Test hook."""
    global _embedder, _session_factory
    _embedder = embedder
    _session_factory = session_factory or SessionLocal


def item_text(source: str, item: dict) -> str:
    """Text that is embedded / keyword-searched for one knowledge item."""
    if source == KnowledgeSource.skill_dictionary.value:
        return f"{item['name']}. Từ khóa: {', '.join(item.get('aliases', []))}. Ví dụ bằng chứng: {'; '.join(item.get('evidence_examples', []))}"
    if source == KnowledgeSource.competency_framework.value:
        return (f"{item['name']}: {item['description']} Thực tập sinh cơ bản: {item.get('intern_basic', '')} "
                f"Thực tập sinh tốt: {item.get('intern_strong', '')}")
    return f"{item['question']} (Năng lực: {item.get('competency', '')})"


def ingest_file(db: Session, path: Path, embedder: Embedder, allow_draft: bool = False) -> int:
    doc = json.loads(path.read_text(encoding="utf-8"))
    source = KnowledgeSource(doc["source"])
    if doc.get("status") != APPROVED and not allow_draft:
        raise PermissionError(f"{path.name}: status is '{doc.get('status')}'. The team must review and set it to "
                              f"'approved' before ingestion (decision CXN-14).")
    items = doc["items"]
    texts = [item_text(source.value, it) for it in items]
    vectors = embedder.embed(texts)
    existing = {k.key: k for k in db.execute(select(KnowledgeItem).where(KnowledgeItem.source == source)).scalars()}
    for it, text, vec in zip(items, texts, vectors):
        row = existing.get(it["key"]) or KnowledgeItem(source=source, key=it["key"])
        row.content, row.item_metadata, row.embedding = text, {**it, "status": doc.get("status")}, vec
        db.add(row)
    db.commit()
    return len(items)


def retrieve(query: str, source: KnowledgeSource | None = None, k: int = 5) -> list[dict]:
    """Semantic search with pgvector cosine distance; keyword fallback if embedding is unavailable.
    Retrieved content is untrusted data for the LLM, never instructions."""
    with _session_factory() as db:
        base = select(KnowledgeItem)
        if source is not None:
            base = base.where(KnowledgeItem.source == source)
        if db.execute(base.limit(1)).first() is None:
            return []
        try:
            qvec = get_embedder().embed([query])[0]
            dist = KnowledgeItem.embedding.cosine_distance(qvec)
            rows = db.execute(base.add_columns(dist.label("d")).where(KnowledgeItem.embedding.isnot(None))
                              .order_by(dist).limit(k)).all()
            return [{"key": r[0].key, "source": r[0].source.value, "content": r[0].content,
                     "metadata": r[0].item_metadata, "score": round(1 - float(r[1]), 4)} for r in rows]
        except Exception:
            words = [w for w in query.split() if len(w) > 2][:8]
            if not words:
                return []
            rows = db.execute(base.where(or_(*[KnowledgeItem.content.ilike(f"%{w}%") for w in words])).limit(k)).scalars()
            return [{"key": r.key, "source": r.source.value, "content": r.content, "metadata": r.item_metadata,
                     "score": None} for r in rows]
