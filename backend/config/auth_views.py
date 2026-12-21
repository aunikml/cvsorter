"""Authentication foundation endpoints (session & token auth)."""

import logging

from django.contrib.auth import authenticate, login, logout
from drf_spectacular.utils import extend_schema
from rest_framework import serializers, status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

audit_logger = logging.getLogger("audit")


class LoginRequestSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True)


class UserInfoSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    username = serializers.CharField()
    email = serializers.EmailField(allow_blank=True)
    is_staff = serializers.BooleanField()


class LoginResponseSerializer(serializers.Serializer):
    token = serializers.CharField()
    user = UserInfoSerializer()


class LoginView(APIView):
    """Authenticate a user and return an API token + session cookie."""

    permission_classes = [AllowAny]

    @extend_schema(
        request=LoginRequestSerializer,
        responses={200: LoginResponseSerializer},
        tags=["Authentication"],
    )
    def post(self, request):
        serializer = LoginRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            request,
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )
        if user is None:
            audit_logger.warning(
                "Failed login attempt for username=%s",
                serializer.validated_data["username"],
            )
            return Response(
                {"detail": "Invalid credentials."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        login(request, user)
        token, _ = Token.objects.get_or_create(user=user)
        audit_logger.info("User logged in username=%s", user.username)
        return Response(
            {
                "token": token.key,
                "user": {
                    "id": user.id,
                    "username": user.username,
                    "email": user.email,
                    "is_staff": user.is_staff,
                },
            }
        )


class LogoutView(APIView):
    """End the current authenticated session."""

    permission_classes = [IsAuthenticated]
    serializer_class = None

    @extend_schema(request=None, responses={200: dict}, tags=["Authentication"])
    def post(self, request):
        username = request.user.username
        logout(request)
        audit_logger.info("User logged out username=%s", username)
        return Response({"detail": "Logged out successfully."})


class CurrentUserView(APIView):
    """Return the currently authenticated user, if any."""

    permission_classes = [AllowAny]

    @extend_schema(responses={200: UserInfoSerializer}, tags=["Authentication"])
    def get(self, request):
        if not request.user or not request.user.is_authenticated:
            return Response({"authenticated": False, "user": None})
        return Response(
            {
                "authenticated": True,
                "user": {
                    "id": request.user.id,
                    "username": request.user.username,
                    "email": request.user.email,
                    "is_staff": request.user.is_staff,
                },
            }
        )
