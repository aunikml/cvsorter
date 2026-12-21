"""Signals to ensure every User automatically receives a UserRoleProfile."""

from django.contrib.auth import get_user_model
from django.db.models.signals import post_save
from django.dispatch import receiver

from apps.accounts.models import UserRole, UserRoleProfile

User = get_user_model()


@receiver(post_save, sender=User)
def ensure_role_profile(sender, instance, created: bool, **kwargs) -> None:
    if created:
        default_role = (
            UserRole.ADMIN
            if (instance.is_superuser or instance.is_staff)
            else UserRole.REVIEWER
        )
        UserRoleProfile.objects.get_or_create(
            user=instance,
            defaults={"role": default_role},
        )
