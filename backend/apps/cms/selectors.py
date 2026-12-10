from __future__ import annotations

from typing import Any

from wagtail.models import Locale

from apps.core.i18n import wagtail_locale

from .models import HomePage, StoryPage


def _locale(lang: str) -> Locale | None:
    return Locale.objects.filter(language_code=wagtail_locale(lang)).first()


def home_content(lang: str) -> dict[str, Any] | None:
    """The home page copy in `lang` only; without it the site shows its built-in copy (no other-language fallback)."""
    locale = _locale(lang)
    page = HomePage.objects.live().filter(locale=locale).first() if locale else None
    if page is None:
        return None
    return {
        "hero_title": page.hero_title,
        "hero_subtitle": page.hero_subtitle,
        "mission": str(page.mission),
        "impact": [{"value": b.value["value"], "label": b.value["label"]} for b in page.impact],
        "land_acknowledgement": page.land_acknowledgement,
    }


def latest_stories(lang: str, limit: int = 3) -> list[dict[str, Any]]:
    locale = _locale(lang)
    if locale is None:
        return []
    qs = StoryPage.objects.live().filter(locale=locale).select_related("cover").order_by("-published_on")
    stories = []
    for page in qs[:limit]:
        cover = page.cover.get_rendition("fill-600x400|format-webp").url if page.cover else None
        stories.append(
            {
                "id": page.pk,
                "slug": page.slug,
                "title": page.title,
                "excerpt": page.excerpt,
                "published_on": page.published_on.isoformat(),
                "cover": cover,
            }
        )
    return stories
