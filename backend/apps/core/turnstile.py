"""Cloudflare Turnstile checks on public forms (docs/DESIGN.md §12, abuse controls).

Forms send the widget's token as `turnstile_token`; views call `verify(request, token)` before doing any
work. With no `TURNSTILE_SECRET_KEY` (development, tests, CI) checks are off and every request passes;
production refuses to start without the key (config/settings/prod.py).

Failures are closed: if Cloudflare cannot be reached, the request is refused with `challenge_failed`
and the visitor can try again.
"""

from __future__ import annotations

import logging
from typing import Any

import httpx
from django.conf import settings
from rest_framework.throttling import BaseThrottle

from .exceptions import DomainError

logger = logging.getLogger(__name__)

SITEVERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
TIMEOUT_SECONDS = 5.0


def enabled() -> bool:
    return bool(getattr(settings, "TURNSTILE_SECRET_KEY", ""))


def client_ip(request: Any) -> str | None:
    """The visitor's address as the throttles see it (honours TRUSTED_PROXY_COUNT)."""
    return BaseThrottle().get_ident(request)


def verify(request: Any, token: Any) -> None:
    if not enabled():
        return
    if not token or not isinstance(token, str) or len(token) > 2048:
        raise DomainError("Please complete the check.", code="challenge_required")
    payload = {"secret": settings.TURNSTILE_SECRET_KEY, "response": token}
    ip = client_ip(request)
    if ip:
        payload["remoteip"] = ip
    try:
        response = httpx.post(SITEVERIFY_URL, data=payload, timeout=TIMEOUT_SECONDS)
        result = response.json()
    except (httpx.HTTPError, ValueError):
        logger.warning("turnstile.unreachable")
        raise DomainError("The check could not be completed. Please try again.", code="challenge_failed") from None
    if result.get("success") is not True:
        logger.info("turnstile.rejected", extra={"codes": result.get("error-codes", [])})
        raise DomainError("The check failed. Please try again.", code="challenge_failed")
