"""Database models for workspace-scoped CV chunks and pgvector embeddings."""

import uuid

from django.conf import settings
from django.db import models
from pgvector.django import HnswIndex, VectorField


class CVChunk(models.Model):
    """Stores a semantic section chunk of a CV document and its pgvector embedding."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    document = models.ForeignKey(
        "documents.Document",
        on_delete=models.CASCADE,
        related_name="chunks",
    )
    candidate = models.ForeignKey(
        "candidates.Candidate",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="chunks",
    )
    workspace = models.ForeignKey(
        "workspaces.RecruitmentWorkspace",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="chunks",
    )
    chunk_index = models.PositiveIntegerField()
    section_name = models.CharField(max_length=120, blank=True, db_index=True)
    content = models.TextField()
    content_hash = models.CharField(max_length=64, blank=True, db_index=True)
    embedding = VectorField(
        dimensions=getattr(settings, "GEMINI_EMBEDDING_DIMENSIONS", 768),
        null=True,
        blank=True,
    )
    embedding_model = models.CharField(max_length=128, blank=True)
    embedding_version = models.CharField(max_length=64, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["document", "chunk_index"]
        constraints = [
            models.UniqueConstraint(
                fields=["document", "chunk_index"],
                name="uniq_chunk_index_per_document",
            ),
        ]
        indexes = [
            models.Index(fields=["document", "chunk_index"], name="idx_chunk_doc_idx"),
            models.Index(
                fields=["workspace", "document"],
                name="idx_chunk_ws_doc",
            ),
            models.Index(
                fields=["candidate", "workspace"],
                name="idx_chunk_cand_ws",
            ),
            HnswIndex(
                name="idx_cvchunk_embedding_hnsw",
                fields=["embedding"],
                m=16,
                ef_construction=64,
                opclasses=["vector_cosine_ops"],
            ),
        ]

    def __str__(self) -> str:
        return f"Chunk {self.chunk_index} ({self.section_name or 'general'}) - {self.document_id}"
