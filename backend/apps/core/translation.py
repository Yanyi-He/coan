"""Member-written content in one language at a time.

The site shows each interface in one language only. Content a member wrote in Chinese is hidden from
the English interface (and the other way round) until a translation exists; the author and moderators
always see it. A model opts in with the `Translatable` mixin:

- the model's source-language field (named by `SOURCE_LANGUAGE_FIELD`, "language" by default) holds the
  language the member wrote in;
- `langs` lists every language the item can be shown in: the source, plus each language with a valid
  translation. Feeds filter on it with `available_in()`, before pagination, so page counts stay right;
- `translations` holds the translated fields, keyed by language:
  {"en": {"f": {"title": "...", "body": "..."}, "src": "<hash of the source>", "by": "mt" | "human",
          "state": "done" | "pending" | "failed", "tries": 0}}
  A machine translation's hash includes the prompt version, so a new prompt redoes it; a person's
  translation is hashed on the source text alone and survives prompt changes. Either is dropped
  when the source text changes.

Items with no text at all (an empty bio) count as available in every language.
"""

from __future__ import annotations

import hashlib
from typing import Any, ClassVar

from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q

from .fields import SUPPORTED_LANGS
from .text import detect_lang

# Bump when the translation prompt changes, so existing translations are redone
PROMPT_VERSION = "1"


class Translatable(models.Model):
    TRANSLATED_FIELDS: ClassVar[tuple[str, ...]] = ()
    SOURCE_LANGUAGE_FIELD: ClassVar[str] = "language"

    langs = ArrayField(models.CharField(max_length=2), default=list, blank=True)
    translations = models.JSONField(default=dict, blank=True)

    class Meta:
        abstract = True

    # -- source --------------------------------------------------------------------------------
    @property
    def source_language(self) -> str:
        return getattr(self, self.SOURCE_LANGUAGE_FIELD) or "en"

    def source_text(self) -> dict[str, str]:
        return {f: getattr(self, f) or "" for f in self.TRANSLATED_FIELDS}

    def source_hash(self, *, prompt: bool = True) -> str:
        return content_hash(self.source_language, self.source_text(), prompt=prompt)

    def has_text(self) -> bool:
        return any(v.strip() for v in self.source_text().values())

    # -- reading -------------------------------------------------------------------------------
    def valid_translation(self, lang: str) -> dict[str, Any] | None:
        """The translation into `lang`, if it is finished and still matches the source."""
        entry = (self.translations or {}).get(lang)
        if not entry or entry.get("state") != "done":
            return None
        if entry.get("src") != self.source_hash(prompt=entry.get("by") != "human"):
            return None
        return entry

    def is_available_in(self, lang: str) -> bool:
        return lang == self.source_language or not self.has_text() or self.valid_translation(lang) is not None

    def text_in(self, field: str, lang: str) -> str:
        """A field in `lang`: the source, a valid translation, or "" when neither exists."""
        if lang == self.source_language:
            return getattr(self, field) or ""
        entry = self.valid_translation(lang)
        if entry is None:
            return "" if self.has_text() else (getattr(self, field) or "")
        return entry.get("f", {}).get(field, "")

    def machine_translated(self, lang: str) -> bool:
        if lang == self.source_language:
            return False
        entry = self.valid_translation(lang)
        return bool(entry and entry.get("by") == "mt")

    # -- writing -------------------------------------------------------------------------------
    def refresh_langs(self) -> list[str]:
        """Recompute `langs` from the source and the translations that still match it."""
        if not self.has_text():
            self.langs = list(SUPPORTED_LANGS)
        else:
            translated = {lang for lang in SUPPORTED_LANGS if self.valid_translation(lang)}
            self.langs = sorted({self.source_language} | translated)
        return self.langs


def content_hash(language: str, fields: dict[str, str], *, prompt: bool = True) -> str:
    """Identifies a source text; with `prompt`, also the prompt version that translated it."""
    parts = [PROMPT_VERSION] if prompt else []
    raw = "\x1f".join([*parts, language, *(f"{k}={fields[k]}" for k in sorted(fields))])
    return hashlib.sha256(raw.encode()).hexdigest()[:32]


def detect_source_language(*texts: str) -> str:
    return detect_lang(" ".join(t for t in texts if t))


def available_in(lang: str, *, user: Any = None, author_field: str = "author") -> Q:
    """Items that can be shown in `lang`, plus everything the signed-in author wrote."""
    q = Q(langs__contains=[lang])
    if user is not None and getattr(user, "is_authenticated", False):
        q |= Q(**{author_field: user})
    return q


def set_human_translation(obj: Translatable, lang: str, fields: dict[str, str]) -> None:
    """Store a translation written by a person (seed data, staff edits). It is kept across prompt
    versions and dropped only when the original text changes."""
    obj.translations = {
        **(obj.translations or {}),
        lang: {"f": fields, "src": obj.source_hash(prompt=False), "by": "human", "state": "done", "tries": 0},
    }
    obj.refresh_langs()
    type(obj).objects.filter(pk=obj.pk).update(translations=obj.translations, langs=obj.langs)
