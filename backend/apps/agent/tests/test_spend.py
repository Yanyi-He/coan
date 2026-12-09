"""The site-wide spend governor: reservations are atomic across processes, settlements are exact."""

import threading

import pytest
from django.db import connection

from agent_runtime.gateway import BudgetExceeded, Usage
from agent_runtime.types import LLMResponse
from apps.agent import runtime_factory
from apps.agent.models import SpendDay
from apps.agent.spend import DatabaseGovernor


@pytest.mark.django_db
def test_reserve_holds_room_and_settle_swaps_it_for_the_real_cost():
    gov = DatabaseGovernor(limit=0.01)
    a = gov.reserve(0.004)
    gov.reserve(0.004)
    with pytest.raises(BudgetExceeded) as exc:
        gov.reserve(0.004)  # 0.012 would pass the limit
    assert exc.value.what == "spend"
    gov.settle(a, Usage(1000, 200, 100, 0.0005), feature="career")
    gov.reserve(0.004)  # the unused 0.0035 came back
    total = SpendDay.objects.get(feature=SpendDay.TOTAL)
    assert total.spent_micros == 500 and total.reserved_micros == 8000 and total.requests == 1
    career = SpendDay.objects.get(feature="career")
    assert career.cached_input_tokens == 200 and career.spent_micros == 500
    snap = gov.snapshot()
    assert snap["limit"] == 0.01 and snap["features"]["career"]["requests"] == 1


@pytest.mark.django_db
def test_a_zero_limit_turns_model_use_off():
    with pytest.raises(BudgetExceeded):
        DatabaseGovernor(limit=0).reserve(0.000001)


@pytest.mark.slow
@pytest.mark.django_db(transaction=True)
def test_the_cap_holds_across_concurrent_connections():
    """40 threads, each its own database connection, reserve 0.003 at once against a 0.05 cap."""
    gov = DatabaseGovernor(limit=0.05)
    barrier = threading.Barrier(40)
    granted, errors = [], []

    def attempt():
        try:
            barrier.wait()
            gov.reserve(0.003)
            granted.append(1)
        except BudgetExceeded:
            pass
        except Exception as exc:  # pragma: no cover - surfaced by the assertion below
            errors.append(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=attempt) for _ in range(40)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert len(granted) == 16  # floor(0.05 / 0.003)
    assert SpendDay.objects.get(feature=SpendDay.TOTAL).reserved_micros == 16 * 3000


class FakeClient:
    available = True
    model = "deepseek-flash"
    name = "openai:deepseek-flash"

    def complete(self, system, messages, *, max_tokens=800, tools=None, timeout=None):
        return LLMResponse("hello", input_tokens=1000, output_tokens=100, cached_input_tokens=800)


@pytest.mark.django_db
def test_every_feature_is_metered_through_get_llm(monkeypatch, settings):
    settings.AGENT = {**settings.AGENT, "DAILY_SPEND_LIMIT": 1.0}
    monkeypatch.setattr(runtime_factory, "get_client", lambda profile=None: FakeClient())
    runtime_factory.reset_llm_cache()
    runtime_factory.get_llm(feature="translate").complete("s", [{"role": "user", "content": "x"}])
    row = SpendDay.objects.get(feature="translate")
    # 200 uncached at 0.3, 800 cached at 0.006, 100 out at 1.2 (per million)
    assert row.spent_micros == round(200 * 0.3 + 800 * 0.006 + 100 * 1.2)
    assert SpendDay.objects.get(feature=SpendDay.TOTAL).reserved_micros == 0
    with pytest.raises(ValueError):
        runtime_factory.get_llm(feature="mining")
