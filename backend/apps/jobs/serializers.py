from __future__ import annotations

from typing import Any

from rest_framework import serializers

from apps.core.i18n import get_request_lang
from apps.core.places import place_in

from .adapters.adzuna import ATTRIBUTION_URL
from .models import JobPosting


class JobCardSerializer(serializers.ModelSerializer):
    """In the reader's language: the title (Chinese once translated, see apps.jobs.titles) and the
    place. Company names stay as the employer writes them."""

    title = serializers.SerializerMethodField()
    title_lang = serializers.SerializerMethodField()
    location = serializers.SerializerMethodField()
    source = serializers.SerializerMethodField()

    class Meta:
        model = JobPosting
        fields = [
            "id", "title", "title_lang", "company", "location", "city", "province", "country", "remote", "category",
            "employment_type", "posted_at", "url", "source",
        ]  # fmt: skip

    def _lang(self) -> str:
        return get_request_lang(self.context.get("request"))

    def get_title(self, obj: JobPosting) -> str:
        return obj.title_zh if self._lang() == "zh" and obj.title_zh else obj.title

    def get_title_lang(self, obj: JobPosting) -> str:
        """ "en" when the Chinese site shows an untranslated title (a job opened by its address)."""
        return "zh" if self._lang() == "zh" and obj.title_zh else "en"

    def get_location(self, obj: JobPosting) -> str:
        lang = self._lang()
        place = place_in(obj.city, obj.province, obj.country, lang)
        return place or ("" if lang == "zh" else obj.location_raw[:120])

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
