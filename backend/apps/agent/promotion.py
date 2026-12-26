"""Optional promo-only calls. No remote balance inference. See docs/OPENAI-CREDITS.md."""

import json
import math
import re
from dataclasses import asdict, dataclass, is_dataclass
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation
from typing import Any

import httpx
from django.conf import settings
from django.db import connection
from django.db.models import F
from django.utils import timezone

from agent_runtime.gateway import BudgetExceeded, Meter, ModelUnavailable, Price, PriceTable, RetryPolicy
from agent_runtime.llm import OpenAICompatibleLLM
from agent_runtime.types import LLMResponse

from .models import PromoGrant

MODEL = "gpt-5.4-mini-2026-03-17"
PRICE = Price(0.75, 0.075, 4.50)
CUTOFF = timedelta(hours=1)


class PromoClient(OpenAICompatibleLLM):
    def _post(self, payload: dict[str, Any], timeout: float | None) -> dict[str, Any]:
        payload["max_completion_tokens"] = payload.pop("max_tokens")
        payload.pop("temperature", None)
        payload["reasoning_effort"] = "none"
        payload["store"] = False
        return super()._post(payload, timeout)


@dataclass
class Promotion:
    client: PromoClient
    organization: str
    expires: datetime
    cap: int
    price = PRICE

    def attempt(self, meter: Meter, method: str, system: str, messages: Any, **kwargs: Any) -> LLMResponse | None:
        # A caller transaction rolling back after an external call must never restore its credits.
        if (
            not connection.get_autocommit()
            or timezone.now() + CUTOFF >= self.expires
            or meter.governor is None
            or meter.feature == "eval"
        ):
            return None
        # Text only. Conservatively count every byte as a token plus framing and tools.
        payload = json.dumps(
            [system, messages, kwargs.get("tools")],
            ensure_ascii=False,
            default=lambda obj: asdict(obj) if is_dataclass(obj) else str(obj),
        )
        tokens = len(payload.encode()) + 512 + 32 * len(messages)
        limit = kwargs["max_tokens"]
        hold = math.ceil(PRICE.cost(tokens, 0, limit) * 1e6)
        # Read the shared switch in the same statement that reserves credit. A client
        # cached in a worker cannot keep using a disabled grant after the switch.
        rows = PromoGrant.objects.filter(organization=self.organization, expires_at=self.expires)
        if not rows.filter(
            enabled=True, stopped=False, used_micros__lte=self.cap - hold, cap_micros__gte=F("used_micros") + hold
        ).update(used_micros=F("used_micros") + hold):
            return None

        # A single attempt, with its own price but sharing the run and site limits.
        preferred = Meter(
            prices=PriceTable({}, PRICE),
            budget=meter.budget,
            governor=meter.governor,
            feature=meter.feature,
            retry=RetryPolicy(attempts=1),
        )
        timeout = kwargs.pop("timeout")

        def send(left: float | None) -> LLMResponse:
            return getattr(self.client, method)(system, messages, **kwargs, timeout=min(left or 20, timeout or 20, 20))

        try:
            result = preferred.send(MODEL, tokens, limit, send)
        except BudgetExceeded:
            rows.update(used_micros=F("used_micros") - hold)
            return None
        except (ModelUnavailable, httpx.HTTPError, ValueError, KeyError, IndexError) as error:
            # Keep the entire hold on ambiguous failures. Stop across processes on quota,
            # auth and spending errors, including an unrecognised 429. Never retry GPT here.
            status = getattr(error, "status", None) or getattr(getattr(error, "response", None), "status_code", None)
            if status in (400, 401, 402, 403, 404, 429):
                rows.update(stopped=True)
            return None
        if result.input_tokens and result.output_tokens:
            actual = math.ceil(PRICE.cost(result.input_tokens, result.cached_input_tokens, result.output_tokens) * 1e6)
            rows.update(used_micros=F("used_micros") - hold + actual)
        return result


def is_deepseek(client: Any) -> bool:
    """The compatibility adapter name alone does not identify the provider."""
    return (
        isinstance(client, OpenAICompatibleLLM)
        and str(client.http.base_url).rstrip("/") in ("https://api.deepseek.com", "https://api.deepseek.com/v1")
        and client.model.startswith("deepseek-")
        and bool(client.http.headers.get("Authorization"))
    )


def configured_promotion(client: Any, cfg: dict[str, Any]) -> Promotion | None:
    p = settings.OPENAI_PROMO
    if (
        not p["confirmed"]
        or not is_deepseek(client)
        or str(client.http.base_url).rstrip("/") != cfg["OPENAI_BASE_URL"].rstrip("/")
        or not cfg["OPENAI_API_KEY"]
        or not re.fullmatch(r"sk-proj-[a-zA-Z0-9_-]+", p["key"])
        or p["key"] == cfg["OPENAI_API_KEY"]
        or not re.fullmatch(r"org-[A-Za-z0-9_-]{1,96}", p["organization"])
        or not re.fullmatch(r"proj_[A-Za-z0-9_-]{1,95}", p["project"])
    ):
        return None
    try:
        expires = datetime.fromisoformat(p["expires"])
        remaining = Decimal(p["remaining"])
        if (
            timezone.is_naive(expires)
            or not CUTOFF < expires - timezone.now() <= timedelta(days=32)
            or not remaining.is_finite()
            or not 1 < remaining <= 500
        ):
            return None
    except (InvalidOperation, ValueError, TypeError):
        return None
    # Leave 20% or $1 unspent, whichever is larger. Never advance a date on our own.
    cap = int(min(remaining * Decimal("0.80"), remaining - 1) * 1_000_000)
    primary = PromoClient(base_url="https://api.openai.com/v1", api_key=p["key"], model=MODEL)
    primary.http.headers.update({"OpenAI-Organization": p["organization"], "OpenAI-Project": p["project"]})
    return Promotion(primary, p["organization"], expires, cap)
