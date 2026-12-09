"""The metered gateway: every request is reserved, timed out, retried and settled."""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest
from pydantic import BaseModel

from agent_runtime.gateway import (
    Budget,
    BudgetExceeded,
    Meter,
    MeteredLLM,
    ModelUnavailable,
    Price,
    PriceTable,
    RetryPolicy,
    Usage,
    estimate_prompt_tokens,
    estimate_tokens,
)
from agent_runtime.structured import complete_json
from agent_runtime.types import LLMResponse

PRICES = PriceTable({"deepseek-flash": Price(0.3, 0.006, 1.2)}, Price(3.0, 0.3, 15.0))


class HTTPError(Exception):
    """Shaped like httpx.HTTPStatusError: the status sits on .response."""

    def __init__(self, status: int, retry_after: str | None = None) -> None:
        super().__init__(f"HTTP {status}")
        self.response = type(
            "R", (), {"status_code": status, "headers": {"retry-after": retry_after} if retry_after else {}}
        )()


class ReadTimeout(Exception):
    pass


class FakeClient:
    model = "deepseek-flash"
    name = "openai:deepseek-flash"
    available = True

    def __init__(self, script: list[LLMResponse | Exception]) -> None:
        self.script = list(script)
        self.timeouts: list[float | None] = []

    def complete(self, system, messages, *, max_tokens=800, tools=None, timeout=None):
        self.timeouts.append(timeout)
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        return step


class LedgerGovernor:
    """In-memory stand-in for apps.agent.spend: atomic reserve against a cap, settle replaces the hold."""

    def __init__(self, limit: float) -> None:
        self.limit, self.held, self.spent = limit, 0.0, 0.0
        self.lock = threading.Lock()
        self.settled: list[Usage] = []

    def reserve(self, amount: float) -> float:
        with self.lock:
            if self.spent + self.held + amount > self.limit:
                raise BudgetExceeded("spend")
            self.held += amount
            return amount

    def settle(self, reservation: float, usage: Usage, *, feature: str) -> None:
        with self.lock:
            self.held -= reservation
            self.spent += usage.cost
            self.settled.append(usage)


def ok(text="hi", *, tokens_in=1000, cached=0, tokens_out=100) -> LLMResponse:
    return LLMResponse(
        text, input_tokens=tokens_in, output_tokens=tokens_out, finish_reason="stop", cached_input_tokens=cached
    )


def meter(**kw) -> Meter:
    kw.setdefault("prices", PRICES)
    kw.setdefault("sleep", lambda s: None)
    kw.setdefault("rng", lambda: 1.0)
    return Meter(**kw)


def test_cached_tokens_are_priced_at_the_cached_rate():
    price = PRICES.for_model("deepseek-flash")
    assert price.cost(1_000_000, 0, 0) == pytest.approx(0.3)
    assert price.cost(1_000_000, 1_000_000, 0) == pytest.approx(0.006)
    assert price.cost(2000, 1500, 1000) == pytest.approx((500 * 0.3 + 1500 * 0.006 + 1000 * 1.2) / 1e6)
    assert PRICES.for_model("deepseek-flash-2027") is price  # prefix match
    assert PRICES.for_model("claude-opus-5-5") == PRICES.default


def test_token_estimate_is_an_upper_bound_for_both_scripts():
    assert estimate_tokens("hello world") >= 11 * 0.3
    assert estimate_tokens("使用 Python 处理数据") >= 6 * 0.6 + 10 * 0.3
    assert estimate_prompt_tokens("sys", [{"role": "user", "content": "abc"}]) > estimate_tokens("sysabc")


def test_every_request_is_counted_and_settled():
    budget, gov = Budget(), LedgerGovernor(limit=1.0)
    llm = MeteredLLM(FakeClient([ok(tokens_in=2000, cached=1500, tokens_out=500)]), meter(budget=budget, governor=gov))
    llm.complete("system", [{"role": "user", "content": "x"}], max_tokens=600)
    assert budget.requests == 1 and budget.input_tokens == 2000 and budget.cached_input_tokens == 1500
    assert budget.cost == pytest.approx(PRICES.for_model("deepseek-flash").cost(2000, 1500, 500))
    assert gov.held == pytest.approx(0) and gov.spent == pytest.approx(budget.cost)


def test_transient_errors_are_retried_honouring_retry_after():
    waits: list[float] = []
    client = FakeClient([HTTPError(429, retry_after="2"), ReadTimeout(), ok()])
    budget = Budget()
    llm = MeteredLLM(client, meter(budget=budget, sleep=waits.append))
    assert llm.complete("s", [{"role": "user", "content": "x"}]).text == "hi"
    assert waits[0] == 2.0  # Retry-After
    assert 0 < waits[1] <= RetryPolicy().cap  # jittered backoff
    assert budget.requests == 3  # each attempt is a request


def test_retries_run_out_as_model_unavailable():
    client = FakeClient([HTTPError(503), HTTPError(503), HTTPError(503)])
    with pytest.raises(ModelUnavailable) as exc:
        MeteredLLM(client, meter(budget=Budget())).complete("s", [{"role": "user", "content": "x"}])
    assert exc.value.attempts == 3 and exc.value.status == 503


def test_client_errors_are_not_retried():
    client = FakeClient([HTTPError(400), ok()])
    with pytest.raises(HTTPError):
        MeteredLLM(client, meter(budget=Budget())).complete("s", [{"role": "user", "content": "x"}])
    assert len(client.script) == 1


def test_no_request_is_sent_when_the_site_cap_has_no_room():
    budget, gov = Budget(), LedgerGovernor(limit=0.0001)
    client = FakeClient([ok()])
    with pytest.raises(BudgetExceeded) as exc:
        MeteredLLM(client, meter(budget=budget, governor=gov)).complete(
            "s", [{"role": "user", "content": "x"}], max_tokens=2000
        )
    assert exc.value.what == "spend"
    assert client.timeouts == []  # nothing was sent
    assert budget.requests == 1 and budget._held_tokens == 0  # the hold was released


def test_token_budget_counts_the_reply_limit_before_sending():
    budget = Budget(max_tokens=3000)
    client = FakeClient([ok(tokens_in=500, tokens_out=100), ok()])
    llm = MeteredLLM(client, meter(budget=budget))
    llm.complete("s", [{"role": "user", "content": "x"}], max_tokens=1000)
    with pytest.raises(BudgetExceeded) as exc:
        llm.complete("s", [{"role": "user", "content": "x"}], max_tokens=2500)  # 600 used + 2500 held > 3000
    assert exc.value.what == "token"


def test_timeout_never_exceeds_the_time_the_run_has_left():
    budget = Budget(max_seconds=30)
    client = FakeClient([ok()])
    MeteredLLM(client, meter(budget=budget)).complete("s", [{"role": "user", "content": "x"}])
    assert 0 < client.timeouts[0] <= 30
    short = Budget(max_seconds=2)  # less than one request needs
    with pytest.raises(BudgetExceeded) as exc:
        MeteredLLM(FakeClient([ok()]), meter(budget=short)).complete("s", [{"role": "user", "content": "x"}])
    assert exc.value.what == "time"


class Reply(BaseModel):
    answer: int


def test_schema_repairs_are_requests_too():
    client = FakeClient([ok("nope"), ok('{"answer": "x"}'), ok('{"answer": 4}')])
    budget = Budget()
    result = complete_json(MeteredLLM(client, meter(budget=budget)), Reply, "s", [{"role": "user", "content": "q"}])
    assert result.value.answer == 4 and result.attempts == 3
    assert budget.requests == 3
    assert result.repair_errors and "answer" in result.repair_errors[1][0]


def test_budget_carries_over_when_a_run_continues():
    first = Budget(max_calls=10)
    llm = MeteredLLM(FakeClient([ok(), ok()]), meter(budget=first))
    llm.complete("s", [{"role": "user", "content": "x"}])
    llm.complete("s", [{"role": "user", "content": "x"}])
    snap = first.snapshot()
    resumed = Budget.restore(snap, max_calls=3)
    assert resumed.requests == 2 and resumed.input_tokens == 2000 and resumed.elapsed >= snap["seconds"]
    llm = MeteredLLM(FakeClient([ok(), ok()]), meter(budget=resumed))
    llm.complete("s", [{"role": "user", "content": "x"}])
    with pytest.raises(BudgetExceeded):
        llm.complete("s", [{"role": "user", "content": "x"}])  # 4th request of the run, limit 3


def test_the_site_cap_holds_under_concurrency():
    """60 parallel requests of about 0.0033 each (reserved at their worst case) against a 0.1 cap: the cap
    is never crossed, and every refused request was refused before anything was sent."""
    gov = LedgerGovernor(limit=0.1)
    sent = []
    lock = threading.Lock()

    class Counting(FakeClient):
        def complete(self, *a, **kw):
            with lock:
                sent.append(1)
            # A real tokenizer gives about 0.3 tokens per English character (DeepSeek's figure); the
            # reservation assumed 0.35, so it is an upper bound. The guarantee rests on that margin.
            return ok(tokens_in=900, tokens_out=2500)

    def one(_):
        llm = MeteredLLM(Counting([]), meter(governor=gov))
        try:
            llm.complete("s", [{"role": "user", "content": "x" * 3000}], max_tokens=2500)
            return True
        except BudgetExceeded:
            return False

    with ThreadPoolExecutor(max_workers=16) as pool:
        results = list(pool.map(one, range(60)))
    assert gov.spent <= 0.1 + 1e-9 and gov.held == pytest.approx(0)
    assert sum(results) == len(sent) < 60


def test_offline_clients_are_not_metered():
    class Offline:
        available = False
        name = "offline"

        def complete(self, system, messages, *, max_tokens=800, tools=None):
            return LLMResponse("offline answer")

    budget = Budget(max_calls=0)
    assert (
        MeteredLLM(Offline(), meter(budget=budget)).complete("s", [{"role": "user", "content": "x"}]).text
        == "offline answer"
    )
    assert budget.requests == 0
