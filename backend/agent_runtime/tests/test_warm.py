"""The prompt-cache warm-up (RunContext.warm): sent only when parallel calls would otherwise all miss."""

from __future__ import annotations

from pydantic import BaseModel

from agent_runtime.harness import Budget, MemoryStore, RunContext
from agent_runtime.types import LLMResponse


class Answer(BaseModel):
    answer: str


class Model:
    available = True

    def __init__(self, model: str) -> None:
        self.model = self.name = model
        self.requests: list[list[dict]] = []

    def complete(self, system, messages, *, max_tokens=800, tools=None, timeout=None):
        self.requests.append(messages)
        return LLMResponse('{"answer": "ok"}', input_tokens=100, output_tokens=5)


def run(models: dict[str, Model], **inputs) -> RunContext:
    return RunContext(
        store=MemoryStore(),
        llm_for=lambda profile: models[profile],
        budget=Budget(),
        lang="en",
        resources={},
        inputs={"warm_cache": True, **inputs},
    )


def test_warm_sends_one_request_that_ends_where_the_shared_turns_end():
    strong = Model("strong-model")
    ctx = run({"strong": strong})
    shared = ctx.shared("panel", "system", "résumé and posting")
    ctx.warm(shared, profile="strong")
    ctx.warm(shared, profile="strong")
    assert strong.requests == [[{"role": "user", "content": "résumé and posting"}]]
    assert [r["agent"] for r in ctx.store.usage] == ["cache.warm"]


def test_no_warm_up_after_a_call_sent_the_turns_to_the_same_model():
    model = Model("one-model")
    ctx = run({"fast": model, "strong": model})
    shared = ctx.shared("panel", "system", "résumé and posting")
    ctx.call_json(Answer, "system", "Find matches.", context=shared, profile="fast", agent="gap")
    ctx.warm(shared, profile="strong")
    assert len(model.requests) == 1  # the gap call only
    assert model.requests[0][0] == {"role": "user", "content": "résumé and posting"}


def test_warm_up_when_the_earlier_call_went_to_another_model():
    fast, strong = Model("small-model"), Model("large-model")
    ctx = run({"fast": fast, "strong": strong})
    shared = ctx.shared("panel", "system", "résumé and posting")
    ctx.call_json(Answer, "system", "Find matches.", context=shared, profile="fast", agent="gap")
    ctx.warm(shared, profile="strong")
    assert len(strong.requests) == 1  # caches are per model


def test_nothing_is_sent_with_warm_cache_off():
    strong = Model("strong-model")
    ctx = run({"strong": strong}, warm_cache=False)
    ctx.warm(ctx.shared("panel", "system", "résumé and posting"), profile="strong")
    assert strong.requests == []
