from datetime import timedelta

import httpx
import pytest
from django.utils import timezone

from agent_runtime.gateway import Budget, Meter, MeteredLLM, PriceTable
from agent_runtime.llm import OpenAICompatibleLLM
from apps.agent.models import PromoGrant
from apps.agent.promotion import configured_promotion
from apps.agent.spend import DatabaseGovernor

pytestmark = pytest.mark.django_db(transaction=True)


def setup_client(settings, *, status=200):
    settings.OPENAI_PROMO = dict(
        confirmed=True,
        key="sk-proj-synthetic",
        organization="org-test",
        project="proj_test",
        remaining="10",
        expires=(timezone.now() + timedelta(days=7)).isoformat(),
    )
    cfg = dict(OPENAI_BASE_URL="https://api.deepseek.com", OPENAI_API_KEY="deep-test")
    deep = OpenAICompatibleLLM(base_url=cfg["OPENAI_BASE_URL"], api_key=cfg["OPENAI_API_KEY"], model="deepseek-flash")
    deep.promotion = configured_promotion(deep, cfg)
    PromoGrant.objects.create(
        organization=deep.promotion.organization,
        expires_at=deep.promotion.expires,
        cap_micros=deep.promotion.cap,
        enabled=True,
    )
    calls = []

    def handle(request):
        primary = request.url.host == "api.openai.com"
        calls.append(request.url.host)
        assert request.headers["authorization"] == ("Bearer sk-proj-synthetic" if primary else "Bearer deep-test")
        if primary:
            assert request.url.path == "/v1/chat/completions"
            assert request.headers["openai-project"] == "proj_test"
            assert b"max_completion_tokens" in request.content and b"thinking" not in request.content
            if status != 200:
                return httpx.Response(status, json={"error": {"code": "credit_balance_exhausted"}})
        return httpx.Response(
            200,
            json={"choices": [{"message": {"content": "ok"}}], "usage": {"prompt_tokens": 10, "completion_tokens": 5}},
        )

    for inner in [deep, deep.promotion.client]:
        inner.http = httpx.Client(
            base_url=inner.http.base_url, headers=inner.http.headers, transport=httpx.MockTransport(handle)
        )
    return (
        MeteredLLM(
            deep,
            Meter(prices=PriceTable.from_config({}), budget=Budget(), governor=DatabaseGovernor(1), feature="coach"),
        ),
        calls,
        cfg,
    )


def test_exhaustion_latches_and_falls_back(settings):
    llm, calls, _ = setup_client(settings, status=429)
    for _ in range(2):
        assert llm.complete("test", []).text == "ok"
    assert calls == ["api.openai.com", "api.deepseek.com", "api.deepseek.com"]
    assert PromoGrant.objects.get().stopped


def test_upper_bound_and_expiry(settings):
    llm, calls, cfg = setup_client(settings)
    llm.complete_structured("JSON", [], schema_name="test", json_schema={})
    grant = PromoGrant.objects.get()
    assert grant.cap_micros == 8000000 and 0 < grant.used_micros < 100
    PromoGrant.objects.update(used_micros=grant.cap_micros - 1)
    llm.complete("test", [])
    PromoGrant.objects.update(used_micros=0)
    llm.inner.promotion.expires = timezone.now() + timedelta(minutes=10)
    llm.complete("test", [])
    assert calls == ["api.openai.com", "api.deepseek.com", "api.deepseek.com"]
    original = settings.OPENAI_PROMO
    for field, value in [("confirmed", False), ("expires", "bad"), ("remaining", "NaN"), ("key", "")]:
        settings.OPENAI_PROMO = {**original, field: value}
        assert configured_promotion(llm.inner, cfg) is None


def test_stream_uses_promotional_meter_and_eval_never_spends_it(settings):
    llm, calls, _ = setup_client(settings)
    assert list(llm.stream("Hi", [])) == ["ok"]
    llm.begin_usage()
    llm.complete("hello", [])
    assert llm.billing()[0].startswith("gpt-5.4-mini")
    llm.meter.feature = "eval"
    llm.complete("hello", [])
    assert calls == ["api.openai.com", "api.openai.com", "api.deepseek.com"]


def test_missing_budget_or_rollback_never_sends_to_openai(settings):
    from django.db import transaction

    llm, calls, _ = setup_client(settings)
    with transaction.atomic():
        llm.complete("hello", [])
    llm.meter.governor = None
    llm.complete("hello", [])
    assert calls == ["api.deepseek.com", "api.deepseek.com"]


def test_two_workers_cannot_spend_the_last_hold_twice(settings):
    import threading
    from concurrent.futures import ThreadPoolExecutor

    from django.db import connection

    llm, calls, _ = setup_client(settings)
    # A single small completion fits, two concurrent upper bounds do not.
    PromoGrant.objects.update(cap_micros=800)
    arrived = threading.Event()
    fallback = threading.Event()
    primary = llm.inner.promotion.client.complete
    original = llm.inner.complete

    def paused(*args, **kwargs):
        arrived.set()
        assert fallback.wait(5)
        return primary(*args, **kwargs)

    def deep(*args, **kwargs):
        fallback.set()
        return original(*args, **kwargs)

    def worker():
        try:
            return llm.complete("hi", [], max_tokens=40).text
        finally:
            connection.close()

    llm.inner.promotion.client.complete = paused
    llm.inner.complete = deep
    with ThreadPoolExecutor(2) as pool:
        first = pool.submit(worker)
        assert arrived.wait(5)
        second = pool.submit(worker)
        assert first.result() == second.result() == "ok"
    assert sorted(calls) == ["api.deepseek.com", "api.openai.com"]


def test_switch_reaches_cached_clients_and_cannot_reopen_stopped_grant(settings, monkeypatch):
    from django.core.management import call_command
    from django.core.management.base import CommandError

    from apps.agent.management.commands import promo_status

    llm, calls, _ = setup_client(settings)
    PromoGrant.objects.all().delete()
    monkeypatch.setattr(promo_status, "get_client", lambda profile: llm.inner)
    llm.complete("test", [])
    call_command("promo_status", use="openai-promo")
    llm.complete("test", [])
    used = PromoGrant.objects.get().used_micros
    call_command("promo_status", use="deepseek")
    llm.complete("test", [])
    assert calls == ["api.deepseek.com", "api.openai.com", "api.deepseek.com"]
    assert used > 0 and PromoGrant.objects.get().used_micros == used
    PromoGrant.objects.update(stopped=True)
    with pytest.raises(CommandError):
        call_command("promo_status", use="openai-promo")
    assert not PromoGrant.objects.get().enabled


def test_switch_without_configuration_is_refused(settings, monkeypatch):
    from django.core.management import call_command
    from django.core.management.base import CommandError

    from agent_runtime.llm import OfflineLLM
    from apps.agent.management.commands import promo_status

    monkeypatch.setattr(promo_status, "get_client", lambda profile: OfflineLLM())
    with pytest.raises(CommandError):
        call_command("promo_status", use="openai-promo")
    assert not PromoGrant.objects.exists()


def test_stop_persists_and_reports_an_unconfigured_base(settings, monkeypatch):
    from django.core.management import call_command
    from django.core.management.base import CommandError

    from agent_runtime.llm import OfflineLLM
    from apps.agent.management.commands import promo_status

    _, calls, _ = setup_client(settings)
    monkeypatch.setattr(promo_status, "get_client", lambda profile: OfflineLLM())
    with pytest.raises(CommandError, match="Promotions disabled"):
        call_command("promo_status", use="deepseek")
    assert not PromoGrant.objects.get().enabled
    assert not calls
