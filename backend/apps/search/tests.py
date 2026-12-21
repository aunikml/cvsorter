"""Unit tests for Search foundation contracts."""

from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIClient

from apps.search.services import (
    HybridSearchService,
    KeywordSearchService,
    QueryEmbeddingService,
    VectorSimilaritySearchService,
)


class SearchFoundationTests(SimpleTestCase):
    def test_phase2_search_methods_raise_not_implemented(self):
        with self.assertRaises(NotImplementedError):
            KeywordSearchService().search("python")
        with self.assertRaises(NotImplementedError):
            VectorSimilaritySearchService().search("python")
        with self.assertRaises(NotImplementedError):
            HybridSearchService().search("python")

    def test_empty_query_embedding_returns_none_vector(self):
        result = QueryEmbeddingService.embed_query("   ")
        self.assertEqual(result.query, "")
        self.assertIsNone(result.vector)

    @override_settings(REQUIRE_API_AUTH=False, GEMINI_API_KEY="")
    def test_search_capabilities_endpoint(self):
        client = APIClient()
        response = client.get("/api/search/capabilities/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["phase"], "foundation")
