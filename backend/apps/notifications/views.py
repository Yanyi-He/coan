from __future__ import annotations

from typing import Any

from rest_framework import permissions, serializers
from rest_framework.generics import ListAPIView
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.fields import tr_strict
from apps.core.i18n import get_request_lang
from apps.core.pagination import CreatedCursorPagination
from apps.core.serializers import UserSummarySerializer

from . import services
from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    actor = UserSummarySerializer(read_only=True)

    class Meta:
        model = Notification
        fields = ["id", "verb", "actor", "target_type", "target_id", "data", "read_at", "created_at"]


def in_reader_language(rows: list[dict[str, Any]], lang: str) -> list[dict[str, Any]]:
    """Titles in the reader's language, resolved when read (a post may have been translated, or
    edited, since). One query per page. An item with no text in `lang` yet gets an empty title, and
    the page uses its untitled wording ("commented on your post")."""
    from apps.forum.models import Post

    post_ids = {r["data"]["post_id"] for r in rows if isinstance(r.get("data", {}).get("post_id"), int)}
    posts = {p.pk: p for p in Post.objects.filter(pk__in=post_ids)} if post_ids else {}
    for r in rows:
        data = dict(r.get("data") or {})
        if "post_id" in data:
            post = posts.get(data["post_id"])
            data["post_title"] = post.text_in("title", lang) if post else ""
            data.pop("excerpt", None)
        if isinstance(data.get("title"), dict):
            data["title"] = tr_strict(data["title"], lang)
        r["data"] = data
    return rows


class NotificationListView(ListAPIView):
    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = CreatedCursorPagination

    def list(self, request: Request, *args: Any, **kwargs: Any) -> Response:
        response = super().list(request, *args, **kwargs)
        in_reader_language(response.data["results"], get_request_lang(request))
        return response

    def get_queryset(self):  # type: ignore[override]
        qs = Notification.objects.filter(recipient=self.request.user).select_related("actor")
        if self.request.GET.get("unread") == "1":
            qs = qs.filter(read_at__isnull=True)
        return qs


class UnreadCountView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request: Request) -> Response:
        from apps.messaging.selectors import unread_message_count

        return Response(
            {
                "notifications": Notification.objects.filter(recipient=request.user, read_at__isnull=True).count(),
                "messages": unread_message_count(request.user),
            }
        )


class MarkReadView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request: Request) -> Response:
        ids = request.data.get("ids")
        updated = services.mark_read(request.user, [int(i) for i in ids] if ids else None)
        return Response({"updated": updated})
