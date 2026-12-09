import pytest

from agent_runtime.llm import OfflineLLM, OpenAICompatibleLLM
from apps.agent import runtime_factory


@pytest.fixture
def deepseek(settings):
    settings.AGENT = {
        **settings.AGENT,
        "PROVIDER": "openai",
        "MODEL": "base-model",
        "OPENAI_BASE_URL": "https://llm.example.test",
        "OPENAI_API_KEY": "test-key",
        "EXTRA_BODY": {"thinking": {"type": "disabled"}},
        "PROFILES": {
            "fast": {"model": "fast-model", "extra_body": None},
            "strong": {"model": "strong-model", "extra_body": None},
            "judge": {"model": "judge-model", "extra_body": {"thinking": {"type": "enabled"}}},
        },
    }
    runtime_factory.reset_llm_cache()
    yield
    runtime_factory.reset_llm_cache()


def test_no_profile_uses_the_default_model(deepseek):
    llm = runtime_factory.get_client()
    assert isinstance(llm, OpenAICompatibleLLM)
    assert llm.model == "base-model"
    assert llm.extra_body == {"thinking": {"type": "disabled"}}


def test_each_profile_gets_its_own_model_and_cached_client(deepseek):
    fast, strong = runtime_factory.get_client("fast"), runtime_factory.get_client("strong")
    assert (fast.model, strong.model) == ("fast-model", "strong-model")
    assert runtime_factory.get_client("fast") is fast


def test_profile_extra_body_overrides_the_global_one(deepseek):
    assert runtime_factory.get_client("judge").extra_body == {"thinking": {"type": "enabled"}}
    assert runtime_factory.get_client("fast").extra_body == {"thinking": {"type": "disabled"}}


def test_extra_body_reaches_the_request_payload(deepseek):
    payload = runtime_factory.get_client("fast")._payload("sys", [{"role": "user", "content": "hi"}], 50)
    assert payload["thinking"] == {"type": "disabled"} and payload["model"] == "fast-model"


def test_unknown_profile_is_rejected(deepseek):
    with pytest.raises(ValueError):
        runtime_factory.get_client("creative")


def test_offline_without_keys(settings):
    settings.AGENT = {**settings.AGENT, "PROVIDER": "auto", "ANTHROPIC_API_KEY": "", "OPENAI_BASE_URL": ""}
    runtime_factory.reset_llm_cache()
    try:
        assert isinstance(runtime_factory.get_client("strong"), OfflineLLM)
    finally:
        runtime_factory.reset_llm_cache()
