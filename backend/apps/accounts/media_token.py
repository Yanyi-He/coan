"""Delegated access to the Shortloop short-video platform.

COAN is the identity provider. The BFF exchanges a member's session for a 10-minute token
scoped to Shortloop (audience-restricted, own signing key). Shortloop's gateway verifies it
and never sees COAN's refresh tokens or signing key.
"""

from __future__ import annotations

import time

import jwt
from django.conf import settings
from rest_framework import permissions
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.core.exceptions import DomainError


class MediaUnavailable(DomainError):
    status_code = 503
    default_code = "media_unavailable"
    default_detail = "Community videos are not available right now."


def absolute(url: str | None) -> str:
    if not url:
        return ""
    if url.startswith(("http://", "https://")):
        return url
    return settings.SITE_URL.rstrip("/") + "/" + url.lstrip("/")


def issue(user) -> dict:
    cfg = settings.SHORTLOOP
    if len(cfg["TOKEN_SECRET"]) < 32:
        raise MediaUnavailable()  # fail closed: never sign with an empty or weak key
    now = int(time.time())
    ttl = int(cfg["TOKEN_TTL_SECONDS"])
    claims = {
        "iss": cfg["ISSUER"],
        "aud": cfg["AUDIENCE"],
        "sub": str(user.pk),
        "iat": now,
        "exp": now + ttl,
        "name": user.username,
        "display_name": user.display_name or user.username,
        "avatar": absolute(user.avatar_url),
        "mod": bool(user.is_moderator),
    }
    return {"token": jwt.encode(claims, cfg["TOKEN_SECRET"], algorithm="HS256"), "expires_in": ttl}


class MediaTokenView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "media_token"

    def post(self, request: Request) -> Response:
        return Response(issue(request.user))
