"""Role-based DRF permission classes for CV Intelligence endpoints."""

from django.conf import settings
from rest_framework.permissions import SAFE_METHODS, BasePermission

from apps.accounts.models import UserRole, get_user_role


class RolePermission(BasePermission):
    """Base RBAC permission enforcing authenticated role membership when REQUIRE_API_AUTH=True."""

    allowed_roles: tuple[str, ...] = ()

    def has_permission(self, request, view) -> bool:
        if not getattr(settings, "REQUIRE_API_AUTH", True):
            return True
        if not request.user or not request.user.is_authenticated:
            return False
        if not request.user.is_active:
            return False
        if not self.allowed_roles:
            return True
        return get_user_role(request.user) in self.allowed_roles


class IsAuthenticatedViewer(RolePermission):
    """Allows any active authenticated role (Admin, Recruiter, Reviewer)."""

    allowed_roles = (UserRole.ADMIN, UserRole.RECRUITER, UserRole.REVIEWER)


class IsRecruiterOrAdmin(RolePermission):
    """Allows Admins and Recruiters (blocks read-only Reviewers)."""

    allowed_roles = (UserRole.ADMIN, UserRole.RECRUITER)


class IsAdminRole(RolePermission):
    """Allows Administrators only."""

    allowed_roles = (UserRole.ADMIN,)


class IsRecruiterWriteOrViewerRead(BasePermission):
    """
    Allows all active roles on read-only methods (GET/HEAD/OPTIONS),
    and restricts write methods to Admins and Recruiters.
    """

    def has_permission(self, request, view) -> bool:
        if not getattr(settings, "REQUIRE_API_AUTH", True):
            return True
        if not request.user or not request.user.is_authenticated or not request.user.is_active:
            return False
        role = get_user_role(request.user)
        if request.method in SAFE_METHODS:
            return role in (UserRole.ADMIN, UserRole.RECRUITER, UserRole.REVIEWER)
        return role in (UserRole.ADMIN, UserRole.RECRUITER)


class WorkspaceDetailPermission(BasePermission):
    """
    GET/HEAD/OPTIONS: Admin, Recruiter, Reviewer
    PATCH/PUT: Admin, Recruiter
    DELETE: Admin only
    """

    def has_permission(self, request, view) -> bool:
        if not getattr(settings, "REQUIRE_API_AUTH", True):
            return True
        if not request.user or not request.user.is_authenticated or not request.user.is_active:
            return False
        role = get_user_role(request.user)
        if request.method in SAFE_METHODS:
            return role in (UserRole.ADMIN, UserRole.RECRUITER, UserRole.REVIEWER)
        if request.method == "DELETE":
            return role == UserRole.ADMIN
        return role in (UserRole.ADMIN, UserRole.RECRUITER)
