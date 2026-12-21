"""URL routes for Search foundation app."""

from django.urls import path

from apps.search.views import SearchCapabilitiesView

urlpatterns = [
    path(
        "search/capabilities/",
        SearchCapabilitiesView.as_view(),
        name="search-capabilities",
    ),
]
