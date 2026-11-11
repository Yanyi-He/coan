from __future__ import annotations

from typing import Any

from rest_framework import serializers

from .fields import SUPPORTED_LANGS, tr
from .i18n import get_request_lang


class I18nTextField(serializers.Field):
    """Reads an I18nField as a plain string in the request language.

    Writes accept either a string (stored under the request language) or a full
    {"en": ..., "zh": ...} object. Pass ``?i18n=full`` to read both languages.
    """

    def to_representation(self, value: dict[str, str]) -> Any:
        request = self.context.get("request")
        if request is not None and request.GET.get("i18n") == "full":
            return {lang: (value or {}).get(lang, "") for lang in SUPPORTED_LANGS}
        return tr(value, get_request_lang(request))

    def to_internal_value(self, data: Any) -> dict[str, str]:
        if isinstance(data, str):
            lang = get_request_lang(self.context.get("request"))
            if not data.strip():
                raise serializers.ValidationError("This field may not be blank.")
            return {lang: data.strip()}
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
    display_name = serializers.CharField(read_only=True)
    avatar = serializers.SerializerMethodField()
    level = serializers.SerializerMethodField()

    def get_avatar(self, obj: Any) -> str | None:
        return getattr(obj, "avatar_url", None)

    def get_level(self, obj: Any) -> str | None:
        account = getattr(obj, "point_account", None)
        return account.level if account else None
