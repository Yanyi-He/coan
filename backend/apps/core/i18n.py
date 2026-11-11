from __future__ import annotations

from django.http import HttpRequest


def get_request_lang(request: HttpRequest | None) -> str:
    """Return 'en' or 'zh' for the current request.

    Priority: ?lang= query param, then the language negotiated by LocaleMiddleware.
    """
    if request is None:
        return "en"
    explicit = request.GET.get("lang") if hasattr(request, "GET") else None
    code = (explicit or getattr(request, "LANGUAGE_CODE", "") or "en").lower()
    return "zh" if code.startswith("zh") else "en"


def wagtail_locale(lang: str) -> str:
    return "zh-hans" if lang == "zh" else "en"
