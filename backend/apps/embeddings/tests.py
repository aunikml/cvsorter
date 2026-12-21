"""Unit tests for CV section chunking, idempotent hashing, and mocked Gemini embeddings."""

from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.test import SimpleTestCase, override_settings

from apps.embeddings.chunking import SectionChunker
from apps.embeddings.services import EmbeddingService


class SectionChunkerTests(SimpleTestCase):
    def test_chunk_sections_preserves_short_sections(self):
        sections = {
            "Professional Summary": "Experienced Python developer.",
            "Technical Skills": "Python, Django, pgvector",
        }
        chunks = SectionChunker.chunk_sections(sections, max_chars=500)
        self.assertEqual(len(chunks), 2)
        self.assertEqual(chunks[0].chunk_index, 0)
        self.assertEqual(chunks[0].section_name, "Professional Summary")
        self.assertIn("Experienced Python developer.", chunks[0].content)

    def test_chunk_sections_splits_long_section_with_overlap(self):
        long_text = "A" * 2500
        chunks = SectionChunker.chunk_sections(
            {"Professional Experience": long_text},
            max_chars=1000,
            overlap_chars=100,
        )
        self.assertGreaterEqual(len(chunks), 3)
        self.assertEqual([c.chunk_index for c in chunks], list(range(len(chunks))))

    @override_settings(GEMINI_API_KEY="")
    def test_embedding_service_gracefully_handles_missing_api_key(self):
        self.assertFalse(EmbeddingService.is_configured())
        self.assertIsNone(EmbeddingService.generate_embedding("sample text"))

    @override_settings(
        GEMINI_API_KEY="mock-key",
        GEMINI_EMBEDDING_MODEL="gemini-embedding-001",
        GEMINI_EMBEDDING_DIMENSIONS=768,
    )
    @patch("google.genai.Client")
    def test_generate_embedding_calls_gemini_sdk_with_configured_dimensions(self, mock_client_cls):
        fake_vec = [0.01] * 768
        mock_client = MagicMock()
        mock_client.models.embed_content.return_value = SimpleNamespace(
            embeddings=[SimpleNamespace(values=fake_vec)]
        )
        mock_client_cls.return_value = mock_client

        result = EmbeddingService.generate_embedding("## Technical Skills\nPython, Django")
        self.assertEqual(len(result), 768)
        mock_client.models.embed_content.assert_called_once()

    def test_content_hash_is_deterministic_for_idempotency(self):
        self.assertEqual(
            EmbeddingService.hash_content("same chunk"),
            EmbeddingService.hash_content("same chunk"),
        )
        self.assertNotEqual(
            EmbeddingService.hash_content("chunk A"),
            EmbeddingService.hash_content("chunk B"),
        )
