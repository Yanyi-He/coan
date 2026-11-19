from __future__ import annotations

import json
from typing import Any

import pytest
from pydantic import BaseModel, Field

from agent_runtime.llm import OfflineLLM
from agent_runtime.schemas import SubQuestions
from agent_runtime.structured import (
    MissingFixtureError,
    StructuredOutputError,
    TruncatedOutputError,
    complete_json,
    extract_json,
    schema_instructions,
)
from agent_runtime.types import ChatMessage, LLMResponse


class Verdict(BaseModel):
    label: str
    score: int = Field(ge=1, le=5)
    reasons: list[str]


class PlainLLM:
    """Returns canned replies in order and records what it was sent. No native structured output."""

    name = "scripted"
    available = True

    def __init__(self, *replies: str | LLMResponse) -> None:
        self.replies = [r if isinstance(r, LLMResponse) else LLMResponse(r, [], 10, 5, "stop") for r in replies]
        self.calls: list[dict[str, Any]] = []

    def complete(self, system, messages, *, max_tokens=800, tools=None):
        self.calls.append({"system": system, "messages": list(messages), "schema_name": None})
        return self.replies.pop(0)


class ScriptedLLM(PlainLLM):
    """Also supports native structured output (JSON mode / forced tool use)."""

    def complete_structured(self, system, messages, *, schema_name, json_schema, max_tokens=2000, temperature=None):
        self.calls.append(
            {"system": system, "messages": list(messages), "schema_name": schema_name, "temperature": temperature}
        )
        return self.replies.pop(0)


GOOD = json.dumps({"label": "fit", "score": 4, "reasons": ["matches"]})
USER = [ChatMessage("user", "Assess this.")]


def test_first_attempt_passes():
    llm = ScriptedLLM(GOOD)
    result = complete_json(llm, Verdict, "Judge it.", USER)
    assert result.value == Verdict(label="fit", score=4, reasons=["matches"])
    assert (result.attempts, result.input_tokens, result.output_tokens) == (1, 10, 5)
    call = llm.calls[0]
    assert call["schema_name"] == "Verdict"
    # JSON mode needs the word "JSON" and the schema in the prompt
    assert "JSON" in call["system"] and '"score"' in call["system"]


def test_validation_error_is_sent_back_and_usage_accumulates():
    bad = json.dumps({"label": "fit", "score": 9, "reasons": ["x"]})
    llm = ScriptedLLM(bad, GOOD)
    result = complete_json(llm, Verdict, "Judge it.", USER)
    assert result.value.score == 4
    assert (result.attempts, result.input_tokens, result.output_tokens) == (2, 20, 10)
    repair = llm.calls[1]["messages"]
    assert repair[-2] == {"role": "assistant", "content": bad}
    assert repair[-1]["role"] == "user" and "score" in repair[-1]["content"]


def test_blank_reply_counts_as_a_failed_attempt():
    # DeepSeek JSON mode may blank out non-JSON content with spaces
    llm = ScriptedLLM("   ", GOOD)
    assert complete_json(llm, Verdict, "Judge it.", USER).attempts == 2
    assert "empty" in llm.calls[1]["messages"][-1]["content"]


def test_exhausted_repairs_raise_with_details():
    llm = ScriptedLLM("nope", "{}", '{"label": 1}')
    with pytest.raises(StructuredOutputError) as info:
        complete_json(llm, Verdict, "Judge it.", USER, max_repairs=2)
    err = info.value
    assert err.attempts == 3 and err.raw == '{"label": 1}'
    assert err.errors and err.input_tokens == 30


def test_fenced_and_wrapped_json_is_parsed():
    llm = ScriptedLLM(f"Sure! Here it is:\n```json\n{GOOD}\n```\nHope that helps.")
    assert complete_json(llm, Verdict, "Judge it.", USER).value.label == "fit"


def test_truncation_is_reported_without_retrying():
    llm = ScriptedLLM(LLMResponse('{"label": "fi', [], 10, 2000, "length"), GOOD)
    with pytest.raises(TruncatedOutputError) as info:
        complete_json(llm, Verdict, "Judge it.", USER, max_tokens=2000)
    assert info.value.attempts == 1
    assert len(llm.calls) == 1


def test_falls_back_to_plain_complete_without_structured_support():
    llm = PlainLLM(GOOD)
    assert complete_json(llm, Verdict, "Judge it.", USER).value.score == 4
    assert llm.calls[0]["schema_name"] is None and "JSON Schema" in llm.calls[0]["system"]


def test_temperature_is_passed_through():
    llm = ScriptedLLM(GOOD)
    complete_json(llm, Verdict, "Judge it.", USER, temperature=0)
    assert llm.calls[0]["temperature"] == 0


def test_offline_fixture_is_used_and_validated():
    OfflineLLM.register_fixture(Verdict, lambda system, messages: {"label": "offline", "score": 3, "reasons": []})
    try:
        result = complete_json(OfflineLLM(), Verdict, "Judge it.", USER)
    finally:
        OfflineLLM._fixtures.pop(Verdict, None)
    assert result.value.label == "offline" and result.input_tokens == 0


def test_offline_without_fixture_raises():
    class Unregistered(BaseModel):
        x: int

    with pytest.raises(MissingFixtureError):
        complete_json(OfflineLLM(), Unregistered, "s", USER)


def test_subquestions_fixture_splits_offline():
    result = complete_json(
        OfflineLLM(), SubQuestions, "s", [ChatMessage("user", "How do I get OHIP and also build credit?")]
    )
    assert len(result.value.subquestions) == 2


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ('{"a": 1}', {"a": 1}),
        ("noise [1, 2] tail", [1, 2]),
        ('x {not json} then {"a": 2}', {"a": 2}),
    ],
)
def test_extract_json(text, expected):
    assert extract_json(text) == expected


def test_extract_json_rejects_text_without_json():
    with pytest.raises(ValueError):
        extract_json("no braces here")


def test_schema_instructions_mention_json():
    assert "JSON" in schema_instructions(Verdict)
