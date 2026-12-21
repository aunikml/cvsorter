"""Role-based access control (RBAC) profile model for Django users."""

import uuid

from django.conf import settings
from django.db import models


class UserRole(models.TextChoices):
    ADMIN = "admin", "Admin"
    RECRUITER = "recruiter", "Recruiter"
    REVIEWER = "reviewer", "Hiring Manager / Reviewer"


ROLE_PERMISSIONS: dict[str, list[str]] = {
    UserRole.ADMIN: [
        "workspace:view",
        "workspace:create",
        "workspace:edit",
        "workspace:delete",
        "cv:view",
        "cv:upload",
        "cv:edit",
        "cv:delete",
        "cv:download",
        "candidate:view",
        "candidate:edit",
        "system:view",
        "users:manage",
    ],
    UserRole.RECRUITER: [
        "workspace:view",
        "workspace:create",
        "workspace:edit",
        "cv:view",
        "cv:upload",
        "cv:edit",
        "cv:delete",
        "cv:download",
        "candidate:view",
        "candidate:edit",
    ],
    UserRole.REVIEWER: [
        "workspace:view",
        "cv:view",
        "cv:download",
        "candidate:view",
    ],
}


class UserRoleProfile(models.Model):
    """Associates each Django User with an RBAC role and optional department."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="role_profile",
    )
    role = models.CharField(
        max_length=24,
        choices=UserRole.choices,
        default=UserRole.REVIEWER,
        db_index=True,
    )
    department = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["user__username"]

    def __str__(self) -> str:
        return f"{self.user.username} ({self.role})"


def get_user_role(user) -> str:
    """Resolve the effective RBAC role for an authenticated Django user."""
    if not user or not getattr(user, "is_authenticated", False):
        return ""
    if getattr(user, "is_superuser", False):
        return UserRole.ADMIN
    try:
        return user.role_profile.role
    except UserRoleProfile.DoesNotExist:
        default_role = UserRole.ADMIN if getattr(user, "is_staff", False) else UserRole.REVIEWER
        profile = UserRoleProfile.objects.create(user=user, role=default_role)
        return profile.role


def get_user_permissions(user) -> list[str]:
    role = get_user_role(user)
    return list(ROLE_PERMISSIONS.get(role, []))
