"""URL routes for Candidates app."""

from django.urls import path

from apps.candidates.views import (
    CandidateDetailView,
    CandidateDocumentsView,
    CandidateListView,
)

urlpatterns = [
    path("candidates/", CandidateListView.as_view(), name="candidate-list"),
    path("candidates/<uuid:pk>/", CandidateDetailView.as_view(), name="candidate-detail"),
    path(
        "candidates/<uuid:pk>/documents/",
        CandidateDocumentsView.as_view(),
        name="candidate-documents",
    ),
]
