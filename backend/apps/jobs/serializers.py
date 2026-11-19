from __future__ import annotations

from typing import Any

from rest_framework import serializers

from .adapters.adzuna import ATTRIBUTION_URL
from .models import JobPosting


class JobCardSerializer(serializers.ModelSerializer):
    location = serializers.SerializerMethodField()
    source = serializers.SerializerMethodField()

    class Meta:
        model = JobPosting
        fields = [
            "id", "title", "company", "location", "city", "province", "country", "remote", "category",
            "employment_type", "posted_at", "url", "source",
        ]  # fmt: skip

    def get_location(self, obj: JobPosting) -> str:
        place = ", ".join(p for p in (obj.city, obj.province) if p)
        return place or obj.location_raw[:120]

    def get_source(self, obj: JobPosting) -> dict[str, Any]:
        src = obj.source
        data: dict[str, Any] = {"key": src.key, "kind": src.kind, "label": src.get_kind_display()}
        if src.is_aggregator:  # Adzuna's terms ask for a linked "Adzuna" label on each listing
            data["attribution_url"] = ATTRIBUTION_URL.get(src.config.get("country", "ca"), ATTRIBUTION_URL["ca"])
        return data


class JobDetailSerializer(JobCardSerializer):
    description_excerpt = serializers.SerializerMethodField()

    class Meta(JobCardSerializer.Meta):
        fields = [*JobCardSerializer.Meta.fields, "description_excerpt"]

    def get_description_excerpt(self, obj: JobPosting) -> str:
        text = obj.description_text or ""
        return text if len(text) <= 1200 else text[:1199].rstrip() + "…"


class CategorySummarySerializer(serializers.Serializer):
    key = serializers.CharField()
    count = serializers.IntegerField()
    latest = JobCardSerializer(many=True)


class JobSummarySerializer(serializers.Serializer):
    updated_at = serializers.DateTimeField(allow_null=True)
    total = serializers.IntegerField()
    categories = CategorySummarySerializer(many=True)
