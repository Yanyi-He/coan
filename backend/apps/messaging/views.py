from __future__ import annotations

from typing import Any

from django.contrib.auth import get_user_model
from django.shortcuts import get_object_or_404
from rest_framework import permissions, serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.serializers import UserSummarySerializer

from . import selectors, services
from .models import Conversation, Message

User = get_user_model()


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = ["id", "sender", "body", "created_at"]


class ConversationSerializer(serializers.ModelSerializer):
    other = serializers.SerializerMethodField()
    unread = serializers.IntegerField(read_only=True, default=0)
    last_body = serializers.CharField(read_only=True, default="")

    class Meta:
        model = Conversation
        fields = ["id", "other", "unread", "last_body", "last_message_at"]

    def get_other(self, obj: Conversation) -> dict[str, Any] | None:
        me = self.context["request"].user
        for link in obj.participants.all():
            if link.user_id != me.pk:
                return UserSummarySerializer(link.user).data
        return None


def _conversation_for(user: Any, pk: int) -> Conversation:
    return get_object_or_404(Conversation, pk=pk, participants__user=user)


class ConversationListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request: Request) -> Response:
        convos = selectors.conversations_for(request.user)[:100]
        return Response({"results": ConversationSerializer(convos, many=True, context={"request": request}).data})

    def post(self, request: Request) -> Response:
        other = get_object_or_404(User, username__iexact=request.data.get("username", ""), is_active=True)
        convo = services.get_or_create_conversation(request.user, other)
        body = str(request.data.get("body", "")).strip()
        if body:
            services.send_message(request.user, convo, body)
        return Response({"id": convo.pk}, status=status.HTTP_201_CREATED)


class MessageListView(APIView):
    """GET ?after=<id> returns only newer messages so clients can poll cheaply."""

    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = "write"

    def get(self, request: Request, pk: int) -> Response:
        convo = _conversation_for(request.user, pk)
        qs = Message.objects.filter(conversation=convo)
        after = request.GET.get("after")
        if after and after.isdigit():
            qs = qs.filter(pk__gt=int(after))
            messages = list(qs.order_by("id")[:200])
        else:
            messages = list(reversed(qs.order_by("-id")[:50]))
        services.mark_read(request.user, convo)
        other = convo.participants.exclude(user=request.user).select_related("user").first()
        return Response(
            {
                "conversation": {"id": convo.pk, "other": UserSummarySerializer(other.user).data if other else None},
                "results": MessageSerializer(messages, many=True).data,
            }
        )

    def post(self, request: Request, pk: int) -> Response:
        convo = _conversation_for(request.user, pk)
        body = str(request.data.get("body", "")).strip()
        if not body:
            return Response({"error": {"code": "empty", "message": "Write a message first."}}, status=400)
        message = services.send_message(request.user, convo, body[:4000])
        return Response(MessageSerializer(message).data, status=status.HTTP_201_CREATED)


class BlockView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request: Request, username: str) -> Response:
        other = get_object_or_404(User, username__iexact=username)
        return Response({"blocked": services.toggle_block(request.user, other)})
