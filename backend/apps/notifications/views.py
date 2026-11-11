from __future__ import annotations

from rest_framework import permissions, serializers
from rest_framework.generics import ListAPIView
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.pagination import CreatedCursorPagination
from apps.core.serializers import UserSummarySerializer

from . import services
from .models import Notification


class NotificationSerializer(serializers.ModelSerializer):
    actor = UserSummarySerializer(read_only=True)

    class Meta:
        model = Notification
        fields = ["id", "verb", "actor", "target_type", "target_id", "data", "read_at", "created_at"]


class NotificationListView(ListAPIView):
    serializer_class = NotificationSerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = CreatedCursorPagination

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
