"""Custom model fields shared across domains."""

from __future__ import annotations

import base64
import hashlib
import logging
from functools import lru_cache
from typing import Any

from cryptography.fernet import Fernet, InvalidToken, MultiFernet
from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

SUPPORTED_LANGS = ("en", "zh")
log = logging.getLogger(__name__)


def tr(value: dict[str, str] | None, lang: str) -> str:
    """Resolve a bilingual value, falling back to the other language.

    Only for output outside the interface (emails, calendar files, points notes), where some text
    beats none. Interface reads use `tr_strict` and list only items that have the language.
    """
    if not value:
        return ""
    if value.get(lang):
        return value[lang]
    for fallback in SUPPORTED_LANGS:
        if value.get(fallback):
            return value[fallback]
    return ""


def tr_strict(value: dict[str, str] | None, lang: str) -> str:
    """A bilingual value in exactly `lang`, or "" (the interface never shows the other language)."""
    text = (value or {}).get(lang) or ""
    return text if text.strip() else ""


def has_text_in(field: str, lang: str) -> Q:
    """Rows whose bilingual `field` has non-empty text in `lang`."""
    return Q(**{f"{field}__has_key": lang}) & ~Q(**{f"{field}__{lang}": ""}) & ~Q(**{f"{field}__{lang}": None})


def require_text_in(value: dict[str, str] | None, lang: str) -> None:
    """Raise a 404 `not_in_language` when a bilingual item has no text in the interface language."""
    from .exceptions import DomainError

    if not tr_strict(value, lang):
        raise DomainError(
            "This page isn't available in this language yet.",
            code="not_in_language",
            status_code=404,
            extra={"languages": sorted(k for k, v in (value or {}).items() if (v or "").strip())},
        )


def i18n(en: str = "", zh: str = "") -> dict[str, str]:
    return {"en": en, "zh": zh}


def validate_i18n(value: Any) -> None:
    if not isinstance(value, dict):
        raise ValidationError("Expected an object with 'en' and/or 'zh' keys.")
    unknown = set(value) - set(SUPPORTED_LANGS)
    if unknown:
        raise ValidationError(f"Unsupported language keys: {', '.join(sorted(unknown))}")
    if not any(isinstance(v, str) and v.strip() for v in value.values()):
        raise ValidationError("At least one language must be provided.")


class I18nField(models.JSONField):
    """Bilingual text stored as JSONB: {"en": "...", "zh": "..."}."""

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        kwargs.setdefault("default", dict)
        validators = list(kwargs.pop("validators", []))
        # Migrations reconstruct the field with the validators it deconstructed to; adding
        # validate_i18n again each time made makemigrations emit a new AlterField on every run.
        if not kwargs.get("blank") and validate_i18n not in validators:
            validators.append(validate_i18n)
        super().__init__(*args, validators=validators, **kwargs)


@lru_cache(maxsize=1)
def _fernet() -> MultiFernet:
    """All configured keys, newest first: new values use the first, old values decrypt with any.

    FIELD_ENCRYPTION_KEYS rotates keys (see `manage.py rotate_field_key`); production refuses to start
    without one (config/settings/prod.py). The SECRET_KEY-derived key exists for development only.
    """
    keys = list(settings.FIELD_ENCRYPTION_KEYS)
    if not keys:
        keys = [base64.urlsafe_b64encode(hashlib.sha256(settings.SECRET_KEY.encode()).digest()).decode()]
    return MultiFernet([Fernet(k.encode()) for k in keys])


class Undecryptable(str):
    """A stored value no configured key can decrypt. It reads as empty; saving the row writes the
    original ciphertext back, so a missing key can never turn into lost data."""

    ciphertext: str

    def __new__(cls, ciphertext: str) -> Undecryptable:
        obj = super().__new__(cls, "")
        obj.ciphertext = ciphertext
        return obj


class EncryptedTextField(models.TextField):
    """Transparently encrypts values at rest with Fernet (AES-128-CBC + HMAC)."""

    def get_prep_value(self, value: Any) -> Any:
        if isinstance(value, Undecryptable):
            return value.ciphertext
        value = super().get_prep_value(value)
        if value in (None, ""):
            return value
        return _fernet().encrypt(str(value).encode()).decode()

    def from_db_value(self, value: Any, expression: Any, connection: Any) -> Any:
        if value in (None, ""):
            return value
        try:
            return _fernet().decrypt(value.encode()).decode()
        except InvalidToken:
            log.error("encrypted_field.undecryptable", extra={"field": f"{self.model._meta.label}.{self.name}"})
            return Undecryptable(value)
