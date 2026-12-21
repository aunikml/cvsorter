"""Search foundation status endpoint (Phase 2 search engine reserved)."""

from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsAuthenticatedViewer
from apps.embeddings.services import EmbeddingService


class SearchCapabilitiesView(APIView):
    """Reports available search foundation modes and readiness."""

    permission_classes = [IsAuthenticatedViewer]

    @extend_schema(tags=["Search"], responses={200: dict})
    def get(self, request):
        return Response(
            {
                "phase": "foundation",
                "modes": {
                    "keyword_search": "planned_phase_2",
                    "vector_similarity_search": "planned_phase_2",
                    "hybrid_search": "planned_phase_2",
                    "query_embedding": (
                        "ready" if EmbeddingService.is_configured() else "awaiting_api_key"
                    ),
                },
            }
        )
