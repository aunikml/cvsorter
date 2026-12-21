"""Hybrid workspace-scoped Candidate Retrieval Engine (pgvector + full-text + structured)."""

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from django.conf import settings
from django.db import connection

from apps.candidates.models import Candidate
from apps.documents.models import Document, ProcessingStatus
from apps.embeddings.models import CVChunk
from apps.recruitment_ai.utils import extract_terms
from apps.search.services import QueryEmbeddingService
from apps.workspaces.models import RecruitmentWorkspace

logger = logging.getLogger(__name__)


@dataclass
class RetrievedCandidate:
    candidate: Candidate
    source_document: Document
    markdown_content: str
    page_count: int
    technical_skills: list[str] = field(default_factory=list)
    education: list[str] = field(default_factory=list)
    experience: list[str] = field(default_factory=list)
    semantic_score: float = 0.0
    keyword_score: float = 0.0
    retrieval_score: float = 0.0
    matched_sections: list[dict[str, Any]] = field(default_factory=list)


class CandidateRetrieverService:
    """
    Retrieves a broad candidate pool (up to pool_size, default 100) strictly
    within the active recruitment workspace, aggregating chunks per unique candidate.
    """

    @classmethod
    def retrieve(
        cls,
        workspace: RecruitmentWorkspace,
        query_text: str,
        additional_criteria: list[str] | None = None,
        pool_size: int | None = None,
    ) -> list[RetrievedCandidate]:
        limit = pool_size or getattr(
            settings, "RECRUITMENT_AI_RETRIEVAL_POOL_SIZE", 100
        )

        # Fetch all active processed documents in this workspace
        docs = list(
            Document.objects.filter(
                workspace=workspace,
                is_deleted=False,
                is_duplicate=False,
                candidate__isnull=False,
                processing_status=ProcessingStatus.COMPLETED,
            )
            .select_related("candidate")
            .prefetch_related("contents", "candidate__profiles")
            .order_by("-uploaded_at")
        )

        if not docs:
            return []

        # Deduplicate by candidate_id (latest document per candidate in this workspace)
        doc_by_candidate: dict[str, Document] = {}
        for doc in docs:
            cid = str(doc.candidate_id)
            if cid not in doc_by_candidate:
                doc_by_candidate[cid] = doc

        combined_query = "\n".join(
            [query_text] + [f"Required additional focus: {c}" for c in (additional_criteria or [])]
        ).strip()
        query_terms = extract_terms(combined_query, min_length=2, limit=40)

        # Generate query embedding once via the shared search contract (never re-embeds CVs)
        try:
            query_vector = QueryEmbeddingService.embed_query(combined_query[:4000]).vector
        except Exception as exc:
            logger.warning("Query embedding failed during retrieval: %s", exc)
            query_vector = None

        # 1. Semantic scores per candidate (pgvector in PostgreSQL or NumPy in SQLite)
        semantic_by_cand, matched_chunks_by_cand = cls._compute_semantic_scores(
            workspace=workspace,
            query_vector=query_vector,
        )

        # 2. Full-text / keyword scores per candidate
        ft_scores = cls._compute_postgres_fulltext_scores(workspace, combined_query)

        retrieved: list[RetrievedCandidate] = []
        for cid, doc in doc_by_candidate.items():
            cand = doc.candidate
            latest_content = doc.contents.first()
            markdown = latest_content.markdown_content if latest_content else ""
            page_count = latest_content.page_count if latest_content else 1

            profile = cand.profiles.first()
            skills = list(profile.technical_skills or []) if profile else []
            education = list(profile.education or []) if profile else []
            experience = list(profile.professional_experience or []) if profile else []

            searchable_blob = "\n".join(
                [
                    cand.full_name or "",
                    cand.professional_summary or "",
                    " ".join(str(s) for s in skills),
                    " ".join(str(e) for e in experience),
                    markdown,
                ]
            ).lower()

            # Keyword + structured match ratio (0.0 .. 1.0)
            if query_terms:
                hits = sum(1 for term in query_terms if term in searchable_blob)
                lex_ratio = hits / len(query_terms)
            else:
                lex_ratio = 0.0

            # Boost explicit additional criteria phrase matches
            extra_boost = 0.0
            if additional_criteria:
                extra_terms = extract_terms(" ".join(additional_criteria), min_length=2, limit=40)
                if extra_terms:
                    extra_hits = sum(1 for t in extra_terms if t in searchable_blob)
                    extra_boost = 0.2 * (extra_hits / len(extra_terms))

            ft_score = ft_scores.get(cid, 0.0)
            kw_score = min(1.0, (lex_ratio * 0.8) + (min(ft_score, 1.0) * 0.2) + extra_boost)

            sem_score = semantic_by_cand.get(cid, 0.0)
            if query_vector is not None and sem_score > 0:
                hybrid = (sem_score * 0.65) + (kw_score * 0.35)
            else:
                hybrid = kw_score

            retrieved.append(
                RetrievedCandidate(
                    candidate=cand,
                    source_document=doc,
                    markdown_content=markdown,
                    page_count=page_count,
                    technical_skills=[str(s) for s in skills],
                    education=[str(e) for e in education],
                    experience=[str(e) for e in experience],
                    semantic_score=round(sem_score, 4),
                    keyword_score=round(kw_score, 4),
                    retrieval_score=round(hybrid, 4),
                    matched_sections=matched_chunks_by_cand.get(cid, [])[:5],
                )
            )

        retrieved.sort(key=lambda r: (r.retrieval_score, r.keyword_score), reverse=True)
        return retrieved[:limit]

    @staticmethod
    def _compute_semantic_scores(
        workspace: RecruitmentWorkspace,
        query_vector: list[float] | None,
    ) -> tuple[dict[str, float], dict[str, list[dict[str, Any]]]]:
        if not query_vector:
            return {}, {}

        scores_by_cand: dict[str, list[tuple[float, dict[str, Any]]]] = {}

        if connection.vendor == "postgresql":
            from pgvector.django import CosineDistance

            chunk_qs = (
                CVChunk.objects.filter(
                    workspace=workspace,
                    candidate__isnull=False,
                    embedding__isnull=False,
                    document__is_deleted=False,
                    document__is_duplicate=False,
                )
                .annotate(distance=CosineDistance("embedding", query_vector))
                .order_by("distance")[:400]
            )
            for chunk in chunk_qs:
                sim = max(0.0, 1.0 - float(chunk.distance or 1.0))
                cid = str(chunk.candidate_id)
                scores_by_cand.setdefault(cid, []).append(
                    (
                        sim,
                        {
                            "section": chunk.section_name,
                            "snippet": chunk.content[:240],
                            "similarity": round(sim, 4),
                        },
                    )
                )
        else:
            # SQLite local mode: vectorized NumPy cosine similarity over stored chunk vectors
            q = np.asarray(query_vector, dtype=np.float32)
            q_norm = float(np.linalg.norm(q))
            if q_norm > 0:
                q = q / q_norm
                chunks = CVChunk.objects.filter(
                    workspace=workspace,
                    candidate__isnull=False,
                    embedding__isnull=False,
                    document__is_deleted=False,
                    document__is_duplicate=False,
                ).only("candidate_id", "section_name", "content", "embedding")

                for chunk in chunks:
                    vec = chunk.embedding
                    if not vec:
                        continue
                    v = np.asarray(vec, dtype=np.float32)
                    v_norm = float(np.linalg.norm(v))
                    if v_norm == 0:
                        continue
                    sim = max(0.0, float(np.dot(q, v / v_norm)))
                    cid = str(chunk.candidate_id)
                    scores_by_cand.setdefault(cid, []).append(
                        (
                            sim,
                            {
                                "section": chunk.section_name,
                                "snippet": chunk.content[:240],
                                "similarity": round(sim, 4),
                            },
                        )
                    )

        agg_scores: dict[str, float] = {}
        top_sections: dict[str, list[dict[str, Any]]] = {}
        for cid, pairs in scores_by_cand.items():
            pairs.sort(key=lambda p: p[0], reverse=True)
            top_sims = [p[0] for p in pairs[:3]]
            agg_scores[cid] = (top_sims[0] * 0.7) + ((sum(top_sims) / len(top_sims)) * 0.3)
            top_sections[cid] = [p[1] for p in pairs[:3]]

        return agg_scores, top_sections

    @staticmethod
    def _compute_postgres_fulltext_scores(
        workspace: RecruitmentWorkspace,
        query_text: str,
    ) -> dict[str, float]:
        if connection.vendor != "postgresql" or not query_text.strip():
            return {}

        from django.contrib.postgres.search import SearchQuery, SearchRank, SearchVector
        from apps.processing.models import CVContent

        terms = extract_terms(query_text, min_length=2, limit=12)
        if not terms:
            return {}

        search_query = SearchQuery(" | ".join(terms), search_type="raw")
        qs = (
            CVContent.objects.filter(
                document__workspace=workspace,
                document__is_deleted=False,
                document__is_duplicate=False,
                document__candidate__isnull=False,
            )
            .annotate(rank=SearchRank(SearchVector("markdown_content"), search_query))
            .filter(rank__gt=0)
            .select_related("document")
        )
        scores: dict[str, float] = {}
        for content in qs:
            cid = str(content.document.candidate_id)
            scores[cid] = max(scores.get(cid, 0.0), float(content.rank or 0.0))
        return scores
