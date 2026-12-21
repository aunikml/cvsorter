"""
Search foundation interfaces for Phase 2 semantic & hybrid candidate search.

Establishes the service contracts for:
- Keyword search
- Vector similarity search (pgvector)
- Hybrid search
- Search query embedding (via Gemini EmbeddingService)

Full ranking, job-description matching, and scoring are deferred to Phase 2.
"""

from dataclasses import dataclass
from typing import Protocol

from apps.embeddings.services import EmbeddingService


@dataclass
class SearchQueryEmbedding:
    query: str
    vector: list[float] | None
    model: str


class BaseSearchBackend(Protocol):
    """Contract for keyword, vector, and hybrid search implementations."""

    def search(self, query: str, limit: int = 20) -> list[dict]:
        ...


class QueryEmbeddingService:
    """Prepares vector embeddings for incoming search queries."""

    @staticmethod
    def embed_query(query: str) -> SearchQueryEmbedding:
        cleaned = (query or "").strip()
        if not cleaned:
            return SearchQueryEmbedding(query="", vector=None, model="")
        vector = EmbeddingService.generate_embedding(cleaned)
        return SearchQueryEmbedding(
            query=cleaned,
            vector=vector,
            model=EmbeddingService.EMBEDDING_VERSION if vector else "",
        )


class KeywordSearchService:
    """Foundation interface for PostgreSQL full-text / keyword CV search."""

    def search(self, query: str, limit: int = 20) -> list[dict]:
        raise NotImplementedError(
            "Keyword search execution will be implemented in Phase 2."
        )


class VectorSimilaritySearchService:
    """Foundation interface for pgvector cosine similarity search over CVChunk."""

    def search(self, query: str, limit: int = 20) -> list[dict]:
        raise NotImplementedError(
            "Vector similarity search execution will be implemented in Phase 2."
        )


class HybridSearchService:
    """Foundation interface combining keyword and pgvector similarity results."""

    def __init__(self) -> None:
        self.keyword_service = KeywordSearchService()
        self.vector_service = VectorSimilaritySearchService()

    def search(self, query: str, limit: int = 20) -> list[dict]:
        raise NotImplementedError(
            "Hybrid search orchestration will be implemented in Phase 2."
        )
