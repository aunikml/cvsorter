"""API permission classes for CV Intelligence System."""

from django.conf import settings
from rest_framework.permissions import BasePermission


class ConfiguredAPIPermission(BasePermission):
    """
    Enforces authentication whenever REQUIRE_API_AUTH is enabled (default in
    production when DEBUG=False). Allows unauthenticated access in local
    development only when explicitly configured via REQUIRE_API_AUTH=False.
    """

    def has_permission(self, request, view) -> bool:
        if not getattr(settings, "REQUIRE_API_AUTH", True):
            return True
        return bool(request.user and request.user.is_authenticated)
