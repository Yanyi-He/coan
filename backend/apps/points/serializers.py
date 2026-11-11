from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.core.i18n import get_request_lang

from .models import PointTransaction
from .rules import LEVELS, RULES_BY_CODE


def rule_title(code: str, lang: str) -> str:
    spec = RULES_BY_CODE.get(code)
    if not spec:
        return code
    return spec.title_zh if lang == "zh" else spec.title_en


class PointTransactionSerializer(serializers.ModelSerializer):
    title = serializers.SerializerMethodField()

    class Meta:
        model = PointTransaction
        fields = ["id", "rule_code", "title", "delta", "balance_after", "ref_type", "ref_id", "note", "created_at"]

    def get_title(self, obj: PointTransaction) -> str:
        return rule_title(obj.rule_code, get_request_lang(self.context.get("request")))


class RuleSerializer(serializers.Serializer):
    code = serializers.CharField()
    amount = serializers.IntegerField()
    title = serializers.CharField()
    daily_cap = serializers.IntegerField(allow_null=True)
    lifetime_cap = serializers.IntegerField(allow_null=True)


def levels_payload(lang: str) -> list[dict[str, Any]]:
    return [
        {"code": code, "min_points": threshold, "title": zh if lang == "zh" else en}
        for threshold, code, en, zh in LEVELS
    ]
