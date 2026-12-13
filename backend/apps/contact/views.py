from __future__ import annotations

from rest_framework import permissions, status
from rest_framework.parsers import FormParser, JSONParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import turnstile
from apps.core.i18n import get_request_lang

from . import services
from .serializers import ContactMessageSerializer


class ContactMessageCreateView(APIView):
    """POST a message from the contact form. Open to visitors, tightly throttled."""

    permission_classes = [permissions.AllowAny]
    parser_classes = [JSONParser, FormParser]
    throttle_scope = "contact"

    def post(self, request: Request) -> Response:
        ser = ContactMessageSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        turnstile.verify(request, request.data.get("turnstile_token"))
        data = ser.validated_data
        if data.get("website"):
            # Honeypot filled in: answer like a success so the bot learns nothing, store nothing.
            return Response({"received": True}, status=status.HTTP_201_CREATED)
        services.submit_message(
            user=request.user,
            lang=get_request_lang(request),
            name=data["name"],
            email=data["email"],
            topic=data["topic"],
            message=data["message"],
        )
        return Response({"received": True}, status=status.HTTP_201_CREATED)
