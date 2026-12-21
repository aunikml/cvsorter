"""Views for Login, Logout, Current User, Password Change, and Admin User Management."""

import logging

from django.contrib.auth import authenticate, get_user_model, login, logout
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import UserRole, UserRoleProfile
from apps.accounts.permissions import IsAdminRole
from apps.accounts.serializers import (
    ChangePasswordSerializer,
    LoginRequestSerializer,
    LoginResponseSerializer,
    UserCreateSerializer,
    UserDetailSerializer,
    UserUpdateSerializer,
)

User = get_user_model()
audit_logger = logging.getLogger("audit")


class LoginView(APIView):
    """Authenticate a user via username/password and return API token + role info."""

    permission_classes = [AllowAny]

    @extend_schema(
        request=LoginRequestSerializer,
        responses={200: LoginResponseSerializer},
        tags=["Authentication"],
    )
    def post(self, request):
        serializer = LoginRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        username = serializer.validated_data["username"].strip()
        password = serializer.validated_data["password"]

        user = authenticate(request, username=username, password=password)
        if user is None:
            audit_logger.warning("Failed login attempt for username=%s", username)
            return Response(
                {"detail": "Invalid username or password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not user.is_active:
            return Response(
                {"detail": "This account has been deactivated."},
                status=status.HTTP_403_FORBIDDEN,
            )

        login(request, user)
        token, _ = Token.objects.get_or_create(user=user)
        audit_logger.info("User logged in username=%s", user.username)
        return Response(
            {
                "token": token.key,
                "user": UserDetailSerializer(user).data,
            }
        )


class LogoutView(APIView):
    """Invalidate API token and end the current session."""

    permission_classes = [IsAuthenticated]
    serializer_class = None

    @extend_schema(request=None, responses={200: dict}, tags=["Authentication"])
    def post(self, request):
        username = request.user.username
        Token.objects.filter(user=request.user).delete()
        logout(request)
        audit_logger.info("User logged out username=%s", username)
        return Response({"detail": "Logged out successfully."})


class CurrentUserView(APIView):
    """Return the authenticated user's profile, RBAC role, and permissions."""

    permission_classes = [AllowAny]

    @extend_schema(responses={200: dict}, tags=["Authentication"])
    def get(self, request):
        if not request.user or not request.user.is_authenticated:
            return Response({"authenticated": False, "user": None})
        return Response(
            {
                "authenticated": True,
                "user": UserDetailSerializer(request.user).data,
            }
        )


class ChangePasswordView(APIView):
    """Allow an authenticated user to change their own password."""

    permission_classes = [IsAuthenticated]

    @extend_schema(
        request=ChangePasswordSerializer,
        responses={200: dict},
        tags=["Authentication"],
    )
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        if not request.user.check_password(serializer.validated_data["current_password"]):
            return Response(
                {"detail": "Current password is incorrect."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        request.user.set_password(serializer.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        audit_logger.info("Password changed username=%s", request.user.username)
        return Response({"detail": "Password updated successfully."})


class UserListCreateView(generics.ListCreateAPIView):
    """Admin-only user listing and creation with RBAC role assignment."""

    permission_classes = [IsAdminRole]

    def get_queryset(self):
        return User.objects.select_related("role_profile").order_by("username")

    def get_serializer_class(self):
        if self.request.method == "POST":
            return UserCreateSerializer
        return UserDetailSerializer

    @extend_schema(tags=["User Management"], responses={200: UserDetailSerializer(many=True)})
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    @extend_schema(
        tags=["User Management"],
        request=UserCreateSerializer,
        responses={201: UserDetailSerializer},
    )
    def post(self, request, *args, **kwargs):
        serializer = UserCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        audit_logger.info(
            "Admin user=%s created user=%s role=%s",
            request.user.username if request.user.is_authenticated else "anonymous",
            user.username,
            user.role_profile.role,
        )
        return Response(UserDetailSerializer(user).data, status=status.HTTP_201_CREATED)


class UserDetailView(APIView):
    """Admin-only view to inspect, update role/status, or deactivate a user."""

    permission_classes = [IsAdminRole]

    @extend_schema(tags=["User Management"], responses={200: UserDetailSerializer})
    def get(self, request, pk):
        user = get_object_or_404(User.objects.select_related("role_profile"), pk=pk)
        return Response(UserDetailSerializer(user).data)

    @extend_schema(
        tags=["User Management"],
        request=UserUpdateSerializer,
        responses={200: UserDetailSerializer},
    )
    def patch(self, request, pk):
        target = get_object_or_404(User.objects.select_related("role_profile"), pk=pk)
        serializer = UserUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        is_self = request.user.is_authenticated and request.user.pk == target.pk
        if is_self:
            if data.get("is_active") is False:
                return Response(
                    {"detail": "You cannot deactivate your own admin account."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if "role" in data and data["role"] != UserRole.ADMIN:
                return Response(
                    {"detail": "You cannot remove your own admin role."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

        for field in ("email", "first_name", "last_name", "is_active"):
            if field in data:
                setattr(target, field, data[field])

        if "password" in data:
            target.set_password(data["password"])

        profile, _ = UserRoleProfile.objects.get_or_create(user=target)
        if "role" in data:
            profile.role = data["role"]
            target.is_staff = data["role"] == UserRole.ADMIN
        if "department" in data:
            profile.department = data["department"]
        profile.save()
        target.save()

        audit_logger.info(
            "Admin user=%s updated user=%s role=%s active=%s",
            request.user.username if request.user.is_authenticated else "anonymous",
            target.username,
            profile.role,
            target.is_active,
        )
        return Response(UserDetailSerializer(target).data)

    @extend_schema(tags=["User Management"], responses={200: dict})
    def delete(self, request, pk):
        target = get_object_or_404(User, pk=pk)
        if request.user.is_authenticated and request.user.pk == target.pk:
            return Response(
                {"detail": "You cannot deactivate your own admin account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        target.is_active = False
        target.save(update_fields=["is_active"])
        Token.objects.filter(user=target).delete()
        audit_logger.info(
            "Admin user=%s deactivated user=%s",
            request.user.username if request.user.is_authenticated else "anonymous",
            target.username,
        )
        return Response({"detail": "User deactivated.", "id": target.id})
