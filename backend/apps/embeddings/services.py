"""Idempotent Gemini embedding service and pgvector persistence per workspace."""

import hashlib
import logging
from typing import Sequence

from django.conf import settings
from django.db import transaction

from apps.documents.models import Document
from apps.embeddings.chunking import ChunkPayload
from apps.embeddings.models import CVChunk

logger = logging.getLogger(__name__)


class EmbeddingService:
    """
    Generates vector embeddings via Gemini API and stores workspace-scoped
    CVChunk records in PostgreSQL + pgvector idempotently.
    """

    EMBEDDING_VERSION = "v1"

    @staticmethod
    def is_configured() -> bool:
        return bool(getattr(settings, "GEMINI_API_KEY", "").strip())

    @staticmethod
    def hash_content(text: str) -> str:
        return hashlib.sha256((text or "").encode("utf-8")).hexdigest()

    @classmethod
    def generate_embedding(cls, text: str) -> list[float] | None:
        """
        Generate an embedding vector for a single text string via Gemini API.
        Returns None if GEMINI_API_KEY is unset.
        """
        api_key = getattr(settings, "GEMINI_API_KEY", "").strip()
        if not api_key:
            return None

        from google import genai
        from google.genai import types

        model_name = getattr(settings, "GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
        dimensions = getattr(settings, "GEMINI_EMBEDDING_DIMENSIONS", 768)

        client = genai.Client(api_key=api_key)
        response = client.models.embed_content(
            model=model_name,
            contents=text,
            config=types.EmbedContentConfig(output_dimensionality=dimensions),
        )
        if response and response.embeddings:
            return list(response.embeddings[0].values)
        return None

    @classmethod
    def persist_document_chunks(
        cls,
        document: Document,
        chunks: Sequence[ChunkPayload],
        force_reembed: bool = False,
    ) -> tuple[int, bool, bool]:
        """
        Idempotently persist CVChunk rows for a document.

        If existing chunks match the exact content hashes and current embedding_model
        (and already possess vectors), skips redundant Gemini API calls.

        Returns:
            tuple[int, bool, bool]: (chunk_count, vectors_generated_or_reused, reused_existing)
        """
        model_name = getattr(settings, "GEMINI_EMBEDDING_MODEL", "gemini-embedding-001")
        api_configured = cls.is_configured()

        incoming_signatures = [
            (item.chunk_index, item.section_name, cls.hash_content(item.content))
            for item in chunks
        ]

        existing_chunks = list(
            CVChunk.objects.filter(document=document).order_by("chunk_index")
        )
        if not force_reembed and existing_chunks and len(existing_chunks) == len(incoming_signatures):
            existing_signatures = [
                (c.chunk_index, c.section_name, c.content_hash)
                for c in existing_chunks
            ]
            all_have_vectors = all(
                c.embedding is not None and c.embedding_model == model_name
                for c in existing_chunks
            )
            if existing_signatures == incoming_signatures and (
                all_have_vectors or not api_configured
            ):
                # Sync workspace/candidate foreign keys if they changed without re-embedding
                CVChunk.objects.filter(document=document).update(
                    candidate=document.candidate,
                    workspace=document.workspace,
                )
                return len(existing_chunks), all_have_vectors, True

        generated_vectors = False
        records: list[CVChunk] = []

        for item in chunks:
            content_hash = cls.hash_content(item.content)
            vector = None
            if api_configured:
                vector = cls.generate_embedding(item.content)
                if vector is not None:
                    generated_vectors = True

            records.append(
                CVChunk(
                    document=document,
                    candidate=document.candidate,
                    workspace=document.workspace,
                    chunk_index=item.chunk_index,
                    section_name=item.section_name,
                    content=item.content,
                    content_hash=content_hash,
                    embedding=vector,
                    embedding_model=model_name if vector is not None else "",
                    embedding_version=cls.EMBEDDING_VERSION if vector is not None else "",
                )
            )

        with transaction.atomic():
            CVChunk.objects.filter(document=document).delete()
            if records:
                CVChunk.objects.bulk_create(records)
        return len(records), generated_vectors, False
