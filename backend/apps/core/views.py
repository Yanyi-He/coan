from __future__ import annotations

from typing import Any

from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import connection, transaction
from rest_framework import permissions
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from .i18n import get_request_lang

HOME_CACHE_VERSION = 4  # 4: one language per interface (no fallback to the other language)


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
        "forum": PostListSerializer(hot_posts(4, lang=lang), many=True, context=ctx).data,
        "events": EventListSerializer(upcoming_events(3, lang=lang), many=True, context=ctx).data,
        "products": ProductListSerializer(featured_products(4, lang=lang), many=True, context=ctx).data,
        "mentorship": public_stats(),
        "leaderboard": monthly_leaderboard(5, lang=lang),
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


class SitemapView(APIView):
    """Member and event pages for the sitemap, each with the languages it can be read in.

    A page is listed only under the languages it exists in, so search engines never index a
    "not available in this language yet" notice.
    """

    permission_classes = [permissions.AllowAny]
    LIMIT = 5000

    def get(self, request: Request) -> Response:
        payload = cache.get("sitemap:v1")
        if payload is None:
            payload = self._build()
            cache.set("sitemap:v1", payload, 60 * 30)
        return Response(payload)

    def _build(self) -> dict[str, Any]:
        from apps.events.models import Event
        from apps.forum.models import ContentStatus, Post

        posts = (
            Post.objects.filter(status=ContentStatus.PUBLISHED)
            .order_by("-updated_at")
            .values("pk", "langs", "updated_at")[: self.LIMIT]
        )
        events = (
            Event.objects.filter(status__in=[Event.Status.PUBLISHED, Event.Status.COMPLETED])
            .order_by("-updated_at")
            .values("slug", "title", "updated_at")[: self.LIMIT]
        )
        return {
            "posts": [
                {"path": f"/forum/p/{p['pk']}", "langs": sorted(p["langs"]), "updated_at": p["updated_at"].isoformat()}
                for p in posts
            ],
            "events": [
                {
                    "path": f"/events/{e['slug']}",
                    "langs": sorted(k for k, v in (e["title"] or {}).items() if (v or "").strip()),
                    "updated_at": e["updated_at"].isoformat(),
                }
                for e in events
            ],
        }
