"""The metered model gateway. Every request to a model provider goes through `MeteredLLM`.

    meter = Meter(prices=PriceTable.from_config(...), budget=run_budget, governor=site_governor, feature="career")
    llm = MeteredLLM(client, meter)          # the same interface as the client it wraps

For every request sent to the provider (a schema repair or a retry is a request of its own):

1. Reserve. The run budget (requests, tokens counting the reply's max_tokens, seconds left) and the
   site-wide spend governor (an upper bound on the request's cost) must both have room; otherwise
   BudgetExceeded is raised and nothing is sent.
2. Send, with timeout = min(the client's own timeout, the time the run has left).
3. Settle. The real usage (input, cached input, output) and its cost are recorded, and the unused
   part of the reservation is released.

Transient failures (HTTP 408, 409, 425, 429 and 5xx, timeouts, dropped connections) are retried with
capped exponential backoff and full jitter, honouring Retry-After, and never past the deadline. When
the retries run out the error is raised as ModelUnavailable, so callers can tell an outage from a bug.

Why reserve an upper bound instead of counting afterwards: several requests run at once (four panel
reviewers, many members), and a cap that is only checked after the fact is overshot by every request
already in flight. Reserving first makes the cap hold under any concurrency; settling returns the
difference, so the cap costs nothing when traffic is far below it.
"""

from __future__ import annotations

import math
import random
import threading
import time
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from .types import ChatMessage, LLMResponse

# Upper-bound token estimate for text we have not sent yet. DeepSeek documents about 0.6 tokens per
# Chinese character and 0.3 per English character; other tokenizers differ, so both get headroom.
_CJK_TOKENS_PER_CHAR = 1.0
_OTHER_TOKENS_PER_CHAR = 0.35
_TOKENS_PER_MESSAGE = 8
# A request that cannot get at least this long before the deadline is not sent.
MIN_REQUEST_SECONDS = 3.0
_RETRYABLE_STATUS = frozenset({408, 409, 425, 429, 500, 502, 503, 504, 529})


class BudgetExceeded(RuntimeError):
    """A limit was reached: the run's requests, tokens or time, or the site's daily spend.

    `what` is one of "call", "token", "time" or "spend". Completed artifacts are kept.
    """

    def __init__(self, what: str) -> None:
        super().__init__(f"The {what} budget is used up.")
        self.what = what


class ModelUnavailable(RuntimeError):
    """The provider kept failing with transient errors until the retries or the deadline ran out."""

    def __init__(self, message: str, *, attempts: int, status: int | None = None) -> None:
        super().__init__(message)
        self.attempts = attempts
        self.status = status


# ---------------------------------------------------------------------------
# Prices and usage
# ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Price:
    """Price per million tokens, in the currency the provider bills the account in."""

    input: float
    cached_input: float
    output: float

    def cost(self, input_tokens: int, cached_input_tokens: int, output_tokens: int) -> float:
        cached = min(cached_input_tokens, input_tokens)
        return ((input_tokens - cached) * self.input + cached * self.cached_input + output_tokens * self.output) / 1e6


class PriceTable:
    """Model name → Price. A name matches an entry exactly or by prefix (the longest wins);
    unknown models get `default`, which should be the most expensive model you might configure."""

    def __init__(self, prices: Mapping[str, Price], default: Price) -> None:
        self._prices = dict(prices)
        self.default = default

    @classmethod
    def from_config(cls, table: Mapping[str, Mapping[str, float]]) -> PriceTable:
        prices = {name: Price(**dict(spec)) for name, spec in table.items() if name != "*"}
        default = Price(**dict(table["*"])) if "*" in table else Price(3.0, 0.3, 15.0)
        return cls(prices, default)

    def for_model(self, model: str) -> Price:
        if model in self._prices:
            return self._prices[model]
        matches = [name for name in self._prices if model.startswith(name)]
        return self._prices[max(matches, key=len)] if matches else self.default


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0.0


def estimate_tokens(text: str) -> int:
    cjk = sum(1 for ch in text if "　" <= ch <= "鿿" or "豈" <= ch <= "﫿" or "＀" <= ch <= "￯")
    return math.ceil(cjk * _CJK_TOKENS_PER_CHAR + (len(text) - cjk) * _OTHER_TOKENS_PER_CHAR)


def estimate_prompt_tokens(system: str, messages: Sequence[ChatMessage | dict[str, Any]]) -> int:
    total = estimate_tokens(system) + _TOKENS_PER_MESSAGE
    for m in messages:
        content = m["content"] if isinstance(m, dict) else m.content
        text = content if isinstance(content, str) else str(content)
        total += estimate_tokens(text) + _TOKENS_PER_MESSAGE
    return total


# ---------------------------------------------------------------------------
# Limits
# ---------------------------------------------------------------------------
class SpendGovernor(Protocol):
    """Site-wide spend cap shared by every process (apps.agent.spend implements it in PostgreSQL)."""

    def reserve(self, amount: float) -> Any:
        """Hold `amount` against today's cap or raise BudgetExceeded("spend"). Returns a reservation handle."""
        ...

    def settle(self, reservation: Any, usage: Usage, *, feature: str) -> None:
        """Replace the held amount with the real cost and record the usage."""
        ...


@dataclass
class Budget:
    """Limits for one run. Thread-safe: panel reviewers call models in parallel.

    `requests` counts every request sent to a provider, repairs and retries included. Usage carries over
    when a run continues later (after the member answers, or after a worker died): see `restore`.
    """

    max_calls: int = 40
    max_tokens: int = 200_000
    max_seconds: float = 480.0
    requests: int = 0
    input_tokens: int = 0
    cached_input_tokens: int = 0
    output_tokens: int = 0
    cost: float = 0.0
    elapsed_before: float = 0.0  # seconds used by earlier segments of the same run
    started: float = field(default_factory=time.monotonic)
    _held_tokens: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @classmethod
    def restore(cls, snapshot: Mapping[str, Any] | None, **limits: Any) -> Budget:
        budget = cls(**limits)
        snap = snapshot or {}
        budget.requests = int(snap.get("requests", 0))
        budget.input_tokens = int(snap.get("input_tokens", 0))
        budget.cached_input_tokens = int(snap.get("cached_input_tokens", 0))
        budget.output_tokens = int(snap.get("output_tokens", 0))
        budget.cost = float(snap.get("cost", 0.0))
        budget.elapsed_before = float(snap.get("seconds", 0.0))
        return budget

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "requests": self.requests,
                "input_tokens": self.input_tokens,
                "cached_input_tokens": self.cached_input_tokens,
                "output_tokens": self.output_tokens,
                "cost": round(self.cost, 6),
                "seconds": round(self.elapsed, 1),
            }

    @property
    def elapsed(self) -> float:
        return self.elapsed_before + (time.monotonic() - self.started)

    @property
    def remaining_seconds(self) -> float:
        return self.max_seconds - self.elapsed

    @property
    def calls(self) -> int:  # kept for callers written before requests were counted
        return self.requests

    def check(self) -> None:
        if self.remaining_seconds <= 0:
            raise BudgetExceeded("time")
        if self.input_tokens + self.output_tokens >= self.max_tokens:
            raise BudgetExceeded("token")

    def hold(self, tokens: int) -> None:
        """Before a request: room for one more request of up to `tokens` tokens, and enough time left."""
        with self._lock:
            if self.remaining_seconds < MIN_REQUEST_SECONDS:
                raise BudgetExceeded("time")
            if self.requests >= self.max_calls:
                raise BudgetExceeded("call")
            if self.input_tokens + self.output_tokens + self._held_tokens + tokens > self.max_tokens:
                raise BudgetExceeded("token")
            self.requests += 1
            self._held_tokens += tokens

    def release(self, tokens: int, usage: Usage) -> None:
        with self._lock:
            self._held_tokens -= tokens
            self.input_tokens += usage.input_tokens
            self.cached_input_tokens += usage.cached_input_tokens
            self.output_tokens += usage.output_tokens
            self.cost += usage.cost

    # The executor and tests use these two directly.
    def reserve(self) -> None:
        self.hold(0)

    def record(self, input_tokens: int, output_tokens: int) -> None:
        self.release(0, Usage(input_tokens=input_tokens, output_tokens=output_tokens))

    def usage(self) -> dict[str, Any]:
        snap = self.snapshot()
        return {**snap, "calls": snap["requests"]}


@dataclass(frozen=True)
class RetryPolicy:
    attempts: int = 3
    base: float = 0.5
    cap: float = 8.0

    def delay(self, retry: int, retry_after: float | None, rng: Callable[[], float]) -> float:
        if retry_after is not None and 0 <= retry_after <= self.cap:
            return retry_after
        return rng() * min(self.cap, self.base * 2**retry)  # full jitter


def classify(exc: BaseException) -> tuple[bool, int | None, float | None]:
    """(retryable, HTTP status, Retry-After seconds) for errors from httpx or the Anthropic SDK."""
    response = getattr(exc, "response", None)
    status = getattr(response, "status_code", None) or getattr(exc, "status_code", None)
    if isinstance(status, int):
        retry_after = None
        headers = getattr(response, "headers", None) or {}
        raw = headers.get("retry-after") if hasattr(headers, "get") else None
        if raw:
            try:
                retry_after = float(raw)
            except ValueError:
                retry_after = None
        return status in _RETRYABLE_STATUS, status, retry_after
    name = type(exc).__name__
    transient = ("Timeout", "ConnectError", "ConnectionError", "RemoteProtocolError", "ReadError", "WriteError")
    return any(t in name for t in transient), None, None


# ---------------------------------------------------------------------------
# Meter and the wrapped client
# ---------------------------------------------------------------------------
class Meter:
    """Accounting shared by every request of one run, or of one feature outside runs (the assistant)."""

    def __init__(
        self,
        *,
        prices: PriceTable,
        budget: Budget | None = None,
        governor: SpendGovernor | None = None,
        feature: str = "other",
        retry: RetryPolicy | None = None,
        sleep: Callable[[float], None] = time.sleep,
        rng: Callable[[], float] = random.random,
    ) -> None:
        self.prices = prices
        self.budget = budget
        self.governor = governor
        self.feature = feature
        self.retry = retry or RetryPolicy()
        self.sleep = sleep
        self.rng = rng

    def timeout(self, default: float | None) -> float | None:
        if self.budget is None:
            return default
        left = self.budget.remaining_seconds
        return left if default is None else min(default, left)

    def send(
        self, model: str, prompt_tokens: int, max_tokens: int, request: Callable[[float | None], LLMResponse]
    ) -> LLMResponse:
        """Reserve, send with retries, settle. `request(timeout)` performs one HTTP request."""
        price = self.prices.for_model(model)
        last_status: int | None = None
        for attempt in range(self.retry.attempts):
            held_tokens = prompt_tokens + max_tokens
            if self.budget is not None:
                self.budget.hold(held_tokens)
            reservation = None
            try:
                if self.governor is not None:
                    reservation = self.governor.reserve(price.cost(prompt_tokens, 0, max_tokens))
            except BaseException:
                if self.budget is not None:
                    self.budget.release(held_tokens, Usage())
                raise
            try:
                resp = request(self.timeout(None))
            except BaseException as exc:
                self._settle(reservation, held_tokens, Usage())
                retryable, status, retry_after = classify(exc)
                last_status = status
                if not retryable or not isinstance(exc, Exception):
                    raise
                wait = self.retry.delay(attempt, retry_after, self.rng)
                left = self.budget.remaining_seconds if self.budget is not None else math.inf
                if attempt + 1 >= self.retry.attempts or wait + MIN_REQUEST_SECONDS > left:
                    raise ModelUnavailable(
                        f"The model provider failed {attempt + 1} time(s): {type(exc).__name__}",
                        attempts=attempt + 1,
                        status=status,
                    ) from exc
                self.sleep(wait)
                continue
            usage = Usage(
                resp.input_tokens,
                resp.cached_input_tokens,
                resp.output_tokens,
                price.cost(resp.input_tokens, resp.cached_input_tokens, resp.output_tokens),
            )
            self._settle(reservation, held_tokens, usage)
            return resp
        raise ModelUnavailable("The model provider kept failing.", attempts=self.retry.attempts, status=last_status)

    def _settle(self, reservation: Any, held_tokens: int, usage: Usage) -> None:
        if self.budget is not None:
            self.budget.release(held_tokens, usage)
        if self.governor is not None and reservation is not None:
            self.governor.settle(reservation, usage, feature=self.feature)


class MeteredLLM:
    """A model client whose every request is reserved, timed out, retried and settled by a Meter."""

    def __init__(self, inner: Any, meter: Meter) -> None:
        self.inner = inner
        self.meter = meter
        self.name = getattr(inner, "name", "unknown")
        self.model = getattr(inner, "model", self.name)
        self.available = getattr(inner, "available", True)
        self._billing = threading.local()

    def begin_usage(self) -> None:
        # Structured repairs can cross providers. Each reviewer keeps a separate accumulator.
        self._billing.calls = []

    def billed(self, response: LLMResponse, primary: Any = None) -> LLMResponse:
        calls = getattr(self._billing, "calls", None)
        if calls is not None:
            model = primary.client.model if primary is not None else self.model
            price = primary.price if primary is not None else self.meter.prices.for_model(model)
            calls.append(
                (model, price.cost(response.input_tokens, response.cached_input_tokens, response.output_tokens))
            )
        return response

    def billing(self) -> tuple[str, float] | None:
        calls = getattr(self._billing, "calls", None)
        if not calls:
            return None
        return "+".join(dict.fromkeys(m for m, _ in calls)), sum(c for _, c in calls)

    # Offline fixtures are looked up through the wrapper (agent_runtime.structured).
    def fixture_for(self, schema: type) -> Any:
        lookup = getattr(self.inner, "fixture_for", None)
        return lookup(schema) if lookup is not None else None

    def _client_timeout(self) -> float | None:
        http = getattr(self.inner, "http", None)
        value = getattr(getattr(http, "timeout", None), "read", None)
        return float(value) if value else None

    def complete(
        self,
        system: str,
        messages: Sequence[ChatMessage | dict[str, Any]],
        *,
        max_tokens: int = 800,
        tools: Any = None,
        timeout: float | None = None,
    ) -> LLMResponse:
        if not self.available:
            return self.inner.complete(system, messages, max_tokens=max_tokens, tools=tools)
        preferred = getattr(self.inner, "promotion", None)
        if preferred is not None:
            result = preferred.attempt(
                self.meter, "complete", system, messages, max_tokens=max_tokens, timeout=timeout, tools=tools
            )
            if result is not None:
                return self.billed(result, preferred)
        prompt = estimate_prompt_tokens(system, messages) + (300 if tools else 0)
        result = self.meter.send(
            self.model,
            prompt,
            max_tokens,
            lambda t: self.inner.complete(
                system, messages, max_tokens=max_tokens, tools=tools, timeout=_min(t, timeout, self._client_timeout())
            ),
        )

        return self.billed(result)

    def complete_structured(
        self,
        system: str,
        messages: Sequence[ChatMessage | dict[str, Any]],
        *,
        schema_name: str,
        json_schema: dict[str, Any],
        max_tokens: int = 2000,
        temperature: float | None = None,
        timeout: float | None = None,
    ) -> LLMResponse:
        if not hasattr(self.inner, "complete_structured"):  # same fallback as structured.complete_json
            return self.complete(system, messages, max_tokens=max_tokens, timeout=timeout)
        preferred = getattr(self.inner, "promotion", None)
        if preferred is not None:
            result = preferred.attempt(
                self.meter,
                "complete_structured",
                system,
                messages,
                max_tokens=max_tokens,
                timeout=timeout,
                schema_name=schema_name,
                json_schema=json_schema,
                temperature=temperature,
            )
            if result is not None:
                return self.billed(result, preferred)
        result = self.meter.send(
            self.model,
            estimate_prompt_tokens(system, messages),
            max_tokens,
            lambda t: self.inner.complete_structured(
                system,
                messages,
                schema_name=schema_name,
                json_schema=json_schema,
                max_tokens=max_tokens,
                temperature=temperature,
                timeout=_min(t, timeout, self._client_timeout()),
            ),
        )

        return self.billed(result)

    def stream(
        self,
        system: str,
        messages: Sequence[ChatMessage | dict[str, Any]],
        *,
        max_tokens: int = 1200,
        timeout: float | None = None,
    ) -> Iterator[str]:
        """Streams are reserved like a request; usage is estimated from the text, as providers only
        report it at the end of the stream (and some never do). Not retried once tokens have flowed."""
        if not self.available:
            yield from self.inner.stream(system, messages, max_tokens=max_tokens)
            return
        # Promo responses are collected before yielding so a quota rejection can switch
        # providers without duplicating a partial answer, and accounting uses actual token counts.
        preferred = getattr(self.inner, "promotion", None)
        if preferred is not None:
            result = preferred.attempt(self.meter, "complete", system, messages, max_tokens=max_tokens, timeout=timeout)
            if result is not None:
                yield result.text
                return
        meter, price = self.meter, self.meter.prices.for_model(self.model)
        prompt = estimate_prompt_tokens(system, messages)
        held = prompt + max_tokens
        if meter.budget is not None:
            meter.budget.hold(held)
        try:
            reservation = meter.governor.reserve(price.cost(prompt, 0, max_tokens)) if meter.governor else None
        except BaseException:
            if meter.budget is not None:
                meter.budget.release(held, Usage())
            raise
        produced: list[str] = []
        try:
            for chunk in self.inner.stream(
                system, messages, max_tokens=max_tokens, timeout=_min(meter.timeout(None), timeout)
            ):
                produced.append(chunk)
                yield chunk
        finally:
            out = min(max_tokens, estimate_tokens("".join(produced)))
            meter._settle(reservation, held, Usage(prompt, 0, out, price.cost(prompt, 0, out)))

    def translate(self, text: str, target: str) -> str:
        if not self.available:
            return self.inner.translate(text, target)
        from . import prompts  # the same prompt the clients use

        lang = "Simplified Chinese" if target == "zh" else "English"
        return self.complete(
            prompts.TRANSLATE.format(target=lang), [ChatMessage("user", text)], max_tokens=2000
        ).text.strip()

    def tool_result_messages(self, response: LLMResponse, results: dict[str, str]) -> list[dict[str, Any]]:
        return self.inner.tool_result_messages(response, results)


def _min(*values: float | None) -> float | None:
    present = [v for v in values if v is not None]
    return min(present) if present else None
