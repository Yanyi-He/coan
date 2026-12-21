from __future__ import annotations

import json

from django.core.cache import cache
from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404
from rest_framework import permissions, serializers, status
from rest_framework.renderers import BaseRenderer, JSONRenderer
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from agent_runtime.checklist import landing_checklist
from apps.core.i18n import get_request_lang
from apps.core.permissions import ensure_verified

from . import concierge, selectors, services
from .models import AgentFeedback, AgentSession, AgentTurn


class TurnSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentTurn
        fields = ["id", "index", "query", "answer", "arm", "citations", "critic", "revised", "rating", "created_at"]


class SessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentSession
        fields = ["id", "title", "lang", "created_at", "updated_at"]


class SessionListView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request: Request) -> Response:
        sessions = AgentSession.objects.filter(user=request.user)[:50]
        return Response({"results": SessionSerializer(sessions, many=True).data})

    def post(self, request: Request) -> Response:
        lang = "en" if request.data.get("lang") == "en" else "zh"
        session = AgentSession.objects.create(user=request.user, lang=lang)
        return Response(SessionSerializer(session).data, status=status.HTTP_201_CREATED)


class SessionDetailView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request: Request, pk: int) -> Response:
        session = get_object_or_404(AgentSession, pk=pk, user=request.user)
        return Response(
            {**SessionSerializer(session).data, "turns": TurnSerializer(session.turns.all(), many=True).data}
        )

    def delete(self, request: Request, pk: int) -> Response:
        get_object_or_404(AgentSession, pk=pk, user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class EventStreamRenderer(BaseRenderer):
    """Lets DRF content negotiation accept `Accept: text/event-stream` (errors are still JSON-encoded)."""

    media_type = "text/event-stream"
    format = "sse"
    charset = "utf-8"

    def render(self, data, accepted_media_type=None, renderer_context=None):  # type: ignore[no-untyped-def]
        return json.dumps(data, ensure_ascii=False).encode()


class AskView(APIView):
    """POST {query} → text/event-stream of plan / retrieval / tool / token / replace / citations / done."""

    permission_classes = [permissions.IsAuthenticated]
    renderer_classes = [JSONRenderer, EventStreamRenderer]
    throttle_scope = "agent"

    def post(self, request: Request, pk: int) -> StreamingHttpResponse:
        ensure_verified(request.user)  # checked before the stream starts, so it is a normal 403
        session = get_object_or_404(AgentSession, pk=pk, user=request.user)
        query = str(request.data.get("query", "")).strip()
        if not query:  # validate before streaming starts, so errors are a normal 400
            return Response({"error": {"code": "empty_query", "message": "Ask a question first."}}, status=400)
        if len(query) > services.MAX_QUERY_CHARS:
            return Response(
                {"error": {"code": "query_too_long", "message": "Keep questions under 2,000 characters."}}, status=400
            )
        if request.data.get("lang") in {"en", "zh"} and request.data["lang"] != session.lang:
            session.lang = request.data["lang"]
            session.save(update_fields=["lang"])
        stream = services.stream_turn(request.user, session, query)
        response = StreamingHttpResponse(stream, content_type="text/event-stream; charset=utf-8")
        response["Cache-Control"] = "no-cache, no-transform"
        response["X-Accel-Buffering"] = "no"
        return response


class FeedbackSerializer(serializers.Serializer):
    rating = serializers.ChoiceField(choices=[-1, 1])
    reasons = serializers.ListField(
        child=serializers.ChoiceField(choices=AgentFeedback.Reason.values), required=False, default=list, max_length=4
    )
    comment = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")


class FeedbackView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request: Request, pk: int) -> Response:
        turn = get_object_or_404(AgentTurn.objects.select_related("session"), pk=pk)
        ser = FeedbackSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        services.give_feedback(request.user, turn, **ser.validated_data)
        return Response({"rating": ser.validated_data["rating"]})


class SignalView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request: Request, pk: int) -> Response:
        turn = get_object_or_404(AgentTurn.objects.select_related("session"), pk=pk)
        services.record_signal(request.user, turn, str(request.data.get("type", "")))
        return Response(status=status.HTTP_204_NO_CONTENT)


class ConciergeSerializer(serializers.Serializer):
    question = serializers.CharField(max_length=concierge.MAX_QUESTION_CHARS)
    previous = serializers.ListField(
        child=serializers.CharField(max_length=concierge.MAX_QUESTION_CHARS),
        required=False,
        default=list,
        max_length=concierge.MAX_PREVIOUS,
    )


class ConciergeView(APIView):
    """POST {question, previous?, turnstile_token?, pass?} → {mode: "model", reply, routes, handoff_settlement}
    or {mode: "keywords", reason}. `pass` in the reply replaces the Turnstile token next time."""

    permission_classes = [permissions.AllowAny]
    throttle_scope = "concierge"

    def post(self, request: Request) -> Response:
        ser = ConciergeSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        new_pass = concierge.check_visitor(
            request, token=request.data.get("turnstile_token"), given_pass=request.data.get("pass")
        )
        data = concierge.answer(
            ser.validated_data["question"], ser.validated_data["previous"], get_request_lang(request)
        )
        if new_pass:
            data["pass"] = new_pass
        return Response(data)


class ChecklistView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request: Request) -> Response:
        tasks = landing_checklist(request.GET.get("province", ""), request.GET.get("status", "permanent_resident"))
        return Response({"results": [t.__dict__ for t in tasks]})


class InsightsView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request: Request) -> Response:
        return Response(cache.get_or_set("agent:insights", selectors.insights, 300))
