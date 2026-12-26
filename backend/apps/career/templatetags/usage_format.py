"""Numbers on the usage page. Nothing to divide by shows as a dash, never as zero."""

from __future__ import annotations

from django import template

register = template.Library()


@register.filter
def share(value: float | None) -> str:
    return "–" if value is None else f"{value:.0%}"


@register.filter
def figure(value: float | None, digits: int = 2) -> str:
    return "–" if value is None else f"{value:.{digits}f}"
