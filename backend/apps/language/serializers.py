from __future__ import annotations

from typing import Any

from rest_framework import serializers

from .models import DailyExpression, SpeakingRequest, WeeklyRead


class ExpressionSerializer(serializers.ModelSerializer):
    class Meta:
        model = DailyExpression
        fields = [
            "id", "phrase", "category", "register", "meaning_en", "meaning_zh", "example_en", "example_zh",
            "origin_en", "origin_zh", "origin_source_name", "origin_source_url", "origin_certainty",
        ]  # fmt: skip


class WeeklyCardSerializer(serializers.ModelSerializer):
    """What the Language page shows before someone opens the reader."""

    source = serializers.SerializerMethodField()
    meta = serializers.SerializerMethodField()
    summary = serializers.SerializerMethodField()

    class Meta:
        model = WeeklyRead
        fields = ["week", "mode", "title", "author", "url", "source", "meta", "summary"]

    def get_source(self, obj: WeeklyRead) -> str:
        return obj.source.name if obj.source else ""

    def get_meta(self, obj: WeeklyRead) -> dict[str, Any]:
        return (obj.payload or {}).get("meta", {})

    def get_summary(self, obj: WeeklyRead) -> dict[str, str]:
        return (obj.payload or {}).get("summary", {})


class WeeklyDetailSerializer(WeeklyCardSerializer):
    payload = serializers.JSONField()

    class Meta(WeeklyCardSerializer.Meta):
        fields = [*WeeklyCardSerializer.Meta.fields, "payload"]


class SpeakingRequestSerializer(serializers.ModelSerializer):
    topic = serializers.CharField(min_length=2, max_length=200)
    availability = serializers.CharField(min_length=2, max_length=300)

    class Meta:
        model = SpeakingRequest
        fields = ["id", "topic", "level", "availability", "status", "partner_name", "scheduled_for", "created_at"]
        read_only_fields = ["id", "status", "partner_name", "scheduled_for", "created_at"]
