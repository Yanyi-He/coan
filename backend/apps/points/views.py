from __future__ import annotations

from django.core.cache import cache
from rest_framework import permissions
from rest_framework.generics import ListAPIView
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.i18n import get_request_lang

from . import selectors, services
from .rules import RULES_BY_CODE
from .serializers import PointTransactionSerializer, levels_payload, rule_title


class RulesView(APIView):
    """Public: how points are earned (shown on the shop and FAQ pages)."""

    permission_classes = [permissions.AllowAny]

    def get(self, request: Request) -> Response:
        lang = get_request_lang(request)
        rules = []
        for code in RULES_BY_CODE:
            rule = services.get_rule(code)
            if rule.active and rule.amount != 0:
                rules.append(
                    {
                        "code": code,
                        "amount": rule.amount,
                        "title": rule_title(code, lang),
                        "daily_cap": rule.daily_cap,
                        "lifetime_cap": rule.lifetime_cap,
                    }
                )
        return Response({"rules": rules, "levels": levels_payload(lang)})


class LedgerView(ListAPIView):
    serializer_class = PointTransactionSerializer
    permission_classes = [permissions.IsAuthenticated]

    def get_queryset(self):  # type: ignore[override]
        return selectors.ledger(self.request.user)


class CheckInView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = "write"

    def post(self, request: Request) -> Response:
        return Response(services.daily_checkin(request.user))


class LeaderboardView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request: Request) -> Response:
        lang = get_request_lang(request)
        data = cache.get_or_set(
            f"points:leaderboard:30d:{lang}", lambda: selectors.monthly_leaderboard(10, lang=lang), 300
        )
        return Response({"results": data})
