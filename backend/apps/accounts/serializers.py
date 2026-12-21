"""Serializers for authentication, current user context, and Admin RBAC user management."""

from django.contrib.auth import get_user_model
from rest_framework import serializers

from apps.accounts.models import (
    UserRole,
    UserRoleProfile,
    get_user_permissions,
    get_user_role,
)

User = get_user_model()


class LoginRequestSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True)


class UserDetailSerializer(serializers.ModelSerializer):
    role = serializers.SerializerMethodField()
    department = serializers.SerializerMethodField()
    permissions = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = [
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "is_staff",
            "is_active",
            "role",
            "department",
            "permissions",
            "date_joined",
            "last_login",
        ]

    def get_role(self, obj) -> str:
        return get_user_role(obj)

    def get_department(self, obj) -> str:
        profile = getattr(obj, "role_profile", None)
        return profile.department if profile else ""

    def get_permissions(self, obj) -> list[str]:
        return get_user_permissions(obj)


class LoginResponseSerializer(serializers.Serializer):
    token = serializers.CharField()
    user = UserDetailSerializer()


class UserCreateSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField(required=False, allow_blank=True)
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    password = serializers.CharField(write_only=True, min_length=8)
    role = serializers.ChoiceField(choices=UserRole.choices, default=UserRole.RECRUITER)
    department = serializers.CharField(max_length=120, required=False, allow_blank=True)

    def validate_username(self, value: str) -> str:
        cleaned = value.strip()
        if User.objects.filter(username__iexact=cleaned).exists():
            raise serializers.ValidationError("A user with this username already exists.")
        return cleaned

    def create(self, validated_data: dict):
        role = validated_data.pop("role", UserRole.RECRUITER)
        department = validated_data.pop("department", "")
        password = validated_data.pop("password")

        user = User.objects.create_user(
            password=password,
            is_staff=(role == UserRole.ADMIN),
            **validated_data,
        )
        profile, _ = UserRoleProfile.objects.get_or_create(user=user)
        profile.role = role
        profile.department = department
        profile.save(update_fields=["role", "department", "updated_at"])
        return user


class UserUpdateSerializer(serializers.Serializer):
    email = serializers.EmailField(required=False, allow_blank=True)
    first_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    last_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    role = serializers.ChoiceField(choices=UserRole.choices, required=False)
    department = serializers.CharField(max_length=120, required=False, allow_blank=True)
    is_active = serializers.BooleanField(required=False)
    password = serializers.CharField(write_only=True, min_length=8, required=False)


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=8)
