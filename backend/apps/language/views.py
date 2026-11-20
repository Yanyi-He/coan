from __future__ import annotations

from datetime import datetime, time, timedelta

from django.core.cache import cache
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, permissions, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.exceptions import DomainError
from apps.core.pagination import StandardPagination

from . import selectors, services
from .models import SpeakingRequest, WeeklyRead
from .serializers import ExpressionSerializer, SpeakingRequestSerializer, WeeklyCardSerializer, WeeklyDetailSerializer

EXPRESSIONS_KEY = "language:expressions:{day}:v1"


class TodaysExpressionsView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request: Request) -> Response:
        day = selectors.today()
        key = EXPRESSIONS_KEY.format(day=day.isoformat())
        data = cache.get(key)
        if data is None:
            data = {
                "date": day.isoformat(),
                "items": ExpressionSerializer(selectors.todays_expressions(day), many=True).data,
            }
            midnight = datetime.combine(day + timedelta(days=1), time.min, tzinfo=selectors.TORONTO)
            ttl = max(60, int((midnight - datetime.now(tz=selectors.TORONTO)).total_seconds()))
            cache.set(key, data, ttl)
        return Response(data)


class LatestWeeklyView(APIView):
    """The current reading in each mode (either may be null)."""

    permission_classes = [permissions.AllowAny]

    def get(self, request: Request) -> Response:
        out = {}
        for mode in WeeklyRead._meta.get_field("mode").choices:
            obj = selectors.latest(mode[0])
            out[mode[0]] = WeeklyCardSerializer(obj).data if obj else None
        return Response(out)


class WeeklyDetailView(APIView):
    permission_classes = [permissions.AllowAny]

    @extend_schema(
        parameters=[OpenApiParameter("mode", str, enum=["full_text", "guided"])], responses=WeeklyDetailSerializer
    )
    def get(self, request: Request, week: str) -> Response:
        try:
            day = datetime.strptime(week, "%Y-%m-%d").date()
        except ValueError as exc:
            raise DomainError("Use a date like 2026-11-16.", code="bad_week", status_code=404) from exc
        mode = request.query_params.get("mode", "full_text")
        obj = get_object_or_404(selectors.published(), week=day, mode=mode)
        return Response(WeeklyDetailSerializer(obj).data)


class WeeklyArchiveView(generics.ListAPIView):
    permission_classes = [permissions.AllowAny]
    serializer_class = WeeklyCardSerializer
    pagination_class = StandardPagination

    def get_queryset(self):  # type: ignore[no-untyped-def]
        return selectors.published().order_by("-week", "mode")


class SpeakingSlotsView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request: Request) -> Response:
        week = services.current_week()
        mine = None
        if request.user.is_authenticated:
            req = SpeakingRequest.objects.filter(
                user=request.user, week=week, status__in=SpeakingRequest.ACTIVE
            ).first()
            mine = SpeakingRequestSerializer(req).data if req else None
        return Response({
            "week": week.week.isoformat(), "capacity": week.capacity, "remaining": week.remaining,
            "price": services.PRICE, "mine": mine,
        })  # fmt: skip


class SpeakingRequestCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = "write"

    def post(self, request: Request) -> Response:
        key = request.headers.get("Idempotency-Key", "").strip()[:80]
        if not key:
            raise DomainError("Missing Idempotency-Key header.", code="idempotency_key_required")
        ser = SpeakingRequestSerializer(data=request.data)
        ser.is_valid(raise_exception=True)
        req = services.request_session(request.user, idempotency_key=key, **ser.validated_data)
        return Response(SpeakingRequestSerializer(req).data, status=status.HTTP_201_CREATED)


class SpeakingRequestCancelView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request: Request, pk: int) -> Response:
        services.cancel(request.user, pk)
        return Response(status=status.HTTP_204_NO_CONTENT)
