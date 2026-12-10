from __future__ import annotations

from typing import Any

from rest_framework import serializers

from .fields import SUPPORTED_LANGS, tr_strict
from .i18n import get_request_lang
from .names import current_lang, display_name_for
from .text import detect_lang


class I18nTextField(serializers.Field):
    """Reads an I18nField as a plain string in the request language, and only that language: a
    missing half reads as "" (lists leave such items out with `fields.has_text_in`).

    Writes accept either a string (stored under the language it is written in, whatever the
    interface language) or a full {"en": ..., "zh": ...} object. ``?i18n=full`` reads both languages.
    """

    def to_representation(self, value: dict[str, str]) -> Any:
        request = self.context.get("request")
        if request is not None and request.GET.get("i18n") == "full":
            return {lang: (value or {}).get(lang, "") for lang in SUPPORTED_LANGS}
        return tr_strict(value, get_request_lang(request))

    def to_internal_value(self, data: Any) -> dict[str, str]:
        if isinstance(data, str):
            if not data.strip():
                raise serializers.ValidationError("This field may not be blank.")
            return {detect_lang(data): data.strip()}
        if isinstance(data, dict):
            cleaned = {k: str(v).strip() for k, v in data.items() if k in SUPPORTED_LANGS}
            if not any(cleaned.values()):
                raise serializers.ValidationError("Provide at least one language.")
            return cleaned
        raise serializers.ValidationError("Expected a string or an {en, zh} object.")


class UserSummarySerializer(serializers.Serializer):
    """Compact author representation used across feeds."""

    id = serializers.IntegerField(read_only=True)
    username = serializers.CharField(read_only=True)
    display_name = serializers.SerializerMethodField()
    avatar = serializers.SerializerMethodField()
    level = serializers.SerializerMethodField()

    def get_display_name(self, obj: Any) -> str:
        # Chinese nicknames read in pinyin on the English site (apps.core.names)
        return display_name_for(obj, current_lang(self.context))

    def get_avatar(self, obj: Any) -> str | None:
        return getattr(obj, "avatar_url", None)

    def get_level(self, obj: Any) -> str | None:
        account = getattr(obj, "point_account", None)
        return account.level if account else None
