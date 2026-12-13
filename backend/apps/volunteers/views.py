from __future__ import annotations

from rest_framework import permissions, status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core import turnstile
from apps.core.i18n import get_request_lang

from . import services
from .serializers import VolunteerApplicationSerializer


class ApplicationCreateView(APIView):
    """POST a volunteer application (multipart when a résumé is attached).

    Open to visitors (no account needed), tightly throttled.
    """

    permission_classes = [permissions.AllowAny]
    parser_classes = [MultiPartParser, FormParser, JSONParser]
    throttle_scope = "volunteer"

    def post(self, request: Request) -> Response:
        ser = VolunteerApplicationSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        turnstile.verify(request, request.data.get("turnstile_token"))
        data = {k: v for k, v in ser.validated_data.items() if k != "consent"}
        application = services.submit_application(user=request.user, lang=get_request_lang(request), **data)
        return Response(VolunteerApplicationSerializer(application).data, status=status.HTTP_201_CREATED)
