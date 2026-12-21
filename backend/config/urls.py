"""Root URL configuration for CV Intelligence System."""

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import (
    SpectacularAPIView,
    SpectacularRedocView,
    SpectacularSwaggerView,
)

urlpatterns = [
    path("admin/", admin.site.urls),
    # OpenAPI & Swagger documentation
    path("api/schema/", SpectacularAPIView.as_view(), name="api-schema"),
    path(
        "api/docs/",
        SpectacularSwaggerView.as_view(url_name="api-schema"),
        name="swagger-ui",
    ),
    path(
        "api/redoc/",
        SpectacularRedocView.as_view(url_name="api-schema"),
        name="redoc",
    ),
    # Domain & Auth/RBAC API routes
    path("api/", include("apps.accounts.urls")),
    path("api/", include("apps.workspaces.urls")),
    path("api/", include("apps.documents.urls")),
    path("api/", include("apps.candidates.urls")),
    path("api/", include("apps.processing.urls")),
    path("api/", include("apps.search.urls")),
    path("api/recruitment-ai/", include("apps.recruitment_ai.urls")),
]
