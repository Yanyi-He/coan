from __future__ import annotations

from rest_framework import permissions, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import DomainError
from apps.core.i18n import get_request_lang

from . import services
from .serializers import SubscribeSerializer, TokenSerializer


class InvalidLink(DomainError):
    status_code = 400
    default_code = "invalid_link"
    default_detail = "This link is invalid or has expired."


class SubscribeView(APIView):
    """POST an address; a confirmation link is emailed. Same answer whether or not it is new."""

    permission_classes = [permissions.AllowAny]
    throttle_scope = "newsletter"

    def post(self, request: Request) -> Response:
        ser = SubscribeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        data = ser.validated_data
        if not data.get("website"):
            services.subscribe(
                email=data["email"],
                lang=get_request_lang(request),
                consent_text=data["consent_text"],
                source=data.get("source") or "footer",
            )
        return Response({"received": True}, status=status.HTTP_202_ACCEPTED)


class ConfirmView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "newsletter_link"

    def post(self, request: Request) -> Response:
        ser = TokenSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            services.confirm(ser.validated_data["token"])
        except services.InvalidToken as exc:
            raise InvalidLink from exc
        return Response({"status": "confirmed"})


class UnsubscribeView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "newsletter_link"

    def post(self, request: Request) -> Response:
        ser = TokenSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        try:
            services.unsubscribe(ser.validated_data["token"])
        except services.InvalidToken as exc:
            raise InvalidLink from exc
        return Response({"status": "unsubscribed"})
