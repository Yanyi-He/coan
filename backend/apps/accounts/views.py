from __future__ import annotations

from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import permissions, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from . import serializers as s
from . import services
from .models import User


class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "auth"

    @extend_schema(request=s.RegisterSerializer, responses={201: s.MeSerializer})
    def post(self, request: Request) -> Response:
        ser = s.RegisterSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        user = services.register_user(
            email=data["email"],
            username=data["username"],
            password=data["password"],
            display_name=data.get("display_name", ""),
            preferred_language=data["preferred_language"],
            referral_code=data.get("referral_code") or None,
            avatar_preset=data.get("avatar_preset", ""),
        )
        refresh = RefreshToken.for_user(user)
        user = User.objects.select_related("point_account").get(pk=user.pk)
        return Response(
            {"access": str(refresh.access_token), "refresh": str(refresh), "user": s.MeSerializer(user).data},
            status=status.HTTP_201_CREATED,
        )


class LoginView(TokenObtainPairView):
    serializer_class = s.LoginSerializer
    throttle_scope = "auth"


class RefreshView(TokenRefreshView):
    throttle_scope = "auth"


class LogoutView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request: Request) -> Response:
        token = request.data.get("refresh")
        if token:
            try:
                RefreshToken(token).blacklist()
            except TokenError:
                pass
        return Response(status=status.HTTP_204_NO_CONTENT)


class VerifyEmailView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "auth"

    @extend_schema(request=s.TokenSerializer)
    def post(self, request: Request) -> Response:
        ser = s.TokenSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        user = services.verify_email(ser.validated_data["token"])
        return Response({"verified": True, "username": user.username})


class ResendVerificationView(APIView):
    throttle_scope = "auth"
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request: Request) -> Response:
        if not request.user.is_email_verified:
            services.send_verification_email(request.user)
        return Response(status=status.HTTP_202_ACCEPTED)


class PasswordResetRequestView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "auth"

    @extend_schema(request=s.EmailSerializer)
    def post(self, request: Request) -> Response:
        ser = s.EmailSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        services.request_password_reset(ser.validated_data["email"])
        return Response(status=status.HTTP_202_ACCEPTED)


class PasswordResetConfirmView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "auth"

    @extend_schema(request=s.PasswordResetConfirmSerializer)
    def post(self, request: Request) -> Response:
        ser = s.PasswordResetConfirmSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        services.reset_password(**ser.validated_data)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ChangePasswordView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=s.ChangePasswordSerializer)
    def post(self, request: Request) -> Response:
        ser = s.ChangePasswordSerializer(data=request.data, context={"request": request})
        ser.is_valid(raise_exception=True)
        request.user.set_password(ser.validated_data["new_password"])
        request.user.save(update_fields=["password"])
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def _me(self, request: Request) -> User:
        return User.objects.select_related("point_account").get(pk=request.user.pk)

    @extend_schema(responses=s.MeSerializer)
    def get(self, request: Request) -> Response:
        return Response(s.MeSerializer(self._me(request)).data)

    @extend_schema(request=s.ProfileUpdateSerializer, responses=s.MeSerializer)
    def patch(self, request: Request) -> Response:
        ser = s.ProfileUpdateSerializer(data=request.data, partial=True)
        ser.is_valid(raise_exception=True)
        services.update_profile(request.user, ser.validated_data)
        return Response(s.MeSerializer(self._me(request)).data)


class AvatarView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request={"multipart/form-data": s.AvatarSerializer}, responses=s.MeSerializer)
    def post(self, request: Request) -> Response:
        ser = s.AvatarSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        services.update_profile(request.user, {}, avatar=ser.validated_data["avatar"])
        user = User.objects.select_related("point_account").get(pk=request.user.pk)
        return Response(s.MeSerializer(user).data)


class PublicProfileView(APIView):
    permission_classes = [permissions.AllowAny]

    @extend_schema(responses=s.PublicUserSerializer)
    def get(self, request: Request, username: str) -> Response:
        qs = (
            User.objects.filter(is_active=True)
            .select_related("point_account")
            .annotate(
                post_count=Count("posts", filter=Q(posts__status="published"), distinct=True),
                karma=Sum("posts__score", filter=Q(posts__status="published"), default=0),
            )
        )
        user = get_object_or_404(qs, username__iexact=username)
        return Response(s.PublicUserSerializer(user, context={"request": request}).data)


class DashboardView(APIView):
    """Single BFF-friendly payload for the member dashboard."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request: Request) -> Response:
        from apps.events.selectors import registrations_for_user
        from apps.events.serializers import RegistrationSerializer
        from apps.mentorship.selectors import matches_for_user
        from apps.mentorship.serializers import MatchSerializer
        from apps.notifications.models import Notification
        from apps.points.selectors import recent_ledger
        from apps.points.serializers import PointTransactionSerializer
        from apps.shop.selectors import redemptions_for_user
        from apps.shop.serializers import RedemptionSerializer

        user = User.objects.select_related("point_account").get(pk=request.user.pk)
        ctx = {"request": request}
        return Response(
            {
                "me": s.MeSerializer(user, context=ctx).data,
                "ledger": PointTransactionSerializer(recent_ledger(user, 8), many=True, context=ctx).data,
                "registrations": RegistrationSerializer(
                    registrations_for_user(user, upcoming_only=True)[:5], many=True, context=ctx
                ).data,
                "matches": MatchSerializer(matches_for_user(user), many=True, context=ctx).data,
                "orders": RedemptionSerializer(redemptions_for_user(user)[:5], many=True, context=ctx).data,
                "unread_notifications": Notification.objects.filter(recipient=user, read_at__isnull=True).count(),
            }
        )
