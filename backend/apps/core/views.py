from __future__ import annotations

import hashlib
from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connection, transaction
from rest_framework import permissions, serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .i18n import get_request_lang

HOME_CACHE_VERSION = 3


class HealthView(APIView):
    """GET /healthz: the process answers. No dependencies, so a database outage does not restart it."""

    permission_classes = [permissions.AllowAny]
    authentication_classes: list[Any] = []
    throttle_classes: list[Any] = []

    def get(self, request: Request) -> Response:
        return Response({"status": "ok"})


class ReadyView(APIView):
    """GET /readyz: can this process serve traffic? Postgres and Redis must answer within a second."""

    permission_classes = [permissions.AllowAny]
    authentication_classes: list[Any] = []
    throttle_classes: list[Any] = []

    def get(self, request: Request) -> Response:
        checks = {"db": "ok", "cache": "ok"}
        try:
            with transaction.atomic(), connection.cursor() as cursor:
                cursor.execute("SET LOCAL statement_timeout = 1000")
                cursor.execute("SELECT 1")
        except Exception:
            checks["db"] = "down"
        try:
            cache.set("health:ping", 1, 5)
            if cache.get("health:ping") != 1:
                raise RuntimeError("cache did not keep a value")
        except Exception:
            checks["cache"] = "down"
        ready = all(v == "ok" for v in checks.values())
        return Response({"status": "ok" if ready else "degraded", **checks}, status=200 if ready else 503)


def build_home_payload(lang: str, request: Request) -> dict[str, Any]:
    """Everything the home page needs, assembled once per language and cached."""
    from apps.cms.selectors import home_content, latest_stories
    from apps.events.selectors import upcoming_events
    from apps.events.serializers import EventListSerializer
    from apps.forum.selectors import hot_posts
    from apps.forum.serializers import PostListSerializer
    from apps.mentorship.selectors import public_stats
    from apps.points.selectors import monthly_leaderboard
    from apps.shop.selectors import featured_products
    from apps.shop.serializers import ProductListSerializer

    ctx = {"request": request}
    user_model = get_user_model()
    return {
        "content": home_content(lang),
        "stories": latest_stories(lang, 3),
        "forum": PostListSerializer(hot_posts(4), many=True, context=ctx).data,
        "events": EventListSerializer(upcoming_events(3), many=True, context=ctx).data,
        "products": ProductListSerializer(featured_products(4), many=True, context=ctx).data,
        "mentorship": public_stats(),
        "leaderboard": monthly_leaderboard(5),
        "stats": {"members": user_model.objects.filter(is_active=True).count()},
    }


class HomeView(APIView):
    """BFF aggregate: one request (and zero SQL queries on a cache hit) for the home page."""

    permission_classes = [permissions.AllowAny]

    def get(self, request: Request) -> Response:
        lang = get_request_lang(request)
        key = f"home:v{HOME_CACHE_VERSION}:{lang}"
        payload = cache.get(key)
        if payload is None:
            # The selectors used here never annotate viewer state, so the payload is safe to share.
            payload = build_home_payload(lang, request)
            cache.set(key, payload, settings.HOME_CACHE_SECONDS)
        return Response(payload)


class TranslateSerializer(serializers.Serializer):
    text = serializers.CharField(max_length=6000)
    target = serializers.ChoiceField(choices=["en", "zh"])


class TranslateView(APIView):
    """On-demand translation of user-generated content, cached by content hash."""

    permission_classes = [permissions.AllowAny]
    throttle_scope = "translate"

    def post(self, request: Request) -> Response:
        from apps.agent.runtime_factory import get_llm

        ser = TranslateSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        text, target = ser.validated_data["text"], ser.validated_data["target"]
        key = "tr:" + hashlib.sha256(f"{target}:{text}".encode()).hexdigest()
        cached = cache.get(key)
        if cached is not None:
            return Response({"text": cached, "cached": True})
        from agent_runtime.gateway import BudgetExceeded, ModelUnavailable

        llm = get_llm(feature="translate")
        if not llm.available:
            return Response({"text": text, "available": False})
        try:
            translated = llm.translate(text, target)
        except (BudgetExceeded, ModelUnavailable):  # the day's model budget is spent, or the provider is down
            return Response({"text": text, "available": False})
        cache.set(key, translated, 60 * 60 * 24 * 30)
        return Response({"text": translated, "cached": False})
