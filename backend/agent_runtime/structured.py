"""Validated structured output: ask for JSON, check it against a pydantic schema, repair on failure.

    result = complete_json(llm, Verdict, system, [ChatMessage("user", text)])
    result.value          # a Verdict instance
    result.input_tokens   # summed over every attempt

Providers that can constrain output natively (JSON mode, forced tool use) implement
`complete_structured`; everything else goes through `complete` with the same instructions.

The schema instructions go at the end of the system prompt by default. `schema_placement="user"` puts them
at the end of the last user message instead, so calls that share their opening turns but want different
schemas (the panel reviewers) keep a word-for-word identical prefix for the provider's prompt cache.
A reply that fails to parse or validate is sent back with the errors, at most `max_repairs`
times. A reply cut off by `max_tokens` is not retried: the same budget would cut it again.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from pydantic import BaseModel, ValidationError

from .types import ChatMessage, LLMResponse

_TRUNCATED = {"length", "max_tokens"}
_MAX_ERRORS_SHOWN = 12


class StructuredOutputError(RuntimeError):
    """The model did not produce a valid object within the allowed attempts."""

    def __init__(
        self,
        message: str,
        *,
        raw: str = "",
        errors: list[str] | None = None,
        attempts: int = 0,
        input_tokens: int = 0,
        output_tokens: int = 0,
        cached_input_tokens: int = 0,
    ) -> None:
        super().__init__(message)
        self.raw = raw
        self.errors = errors or []
        self.attempts = attempts
        self.input_tokens = input_tokens
        self.output_tokens = output_tokens
        self.cached_input_tokens = cached_input_tokens


class TruncatedOutputError(StructuredOutputError):
    """The reply hit max_tokens before the JSON was complete. Raise the budget or shrink the task."""


class MissingFixtureError(StructuredOutputError):
    """Offline mode has no registered fixture for this schema."""


@dataclass
class StructuredResult[T: BaseModel]:
    value: T
    input_tokens: int
    output_tokens: int
    attempts: int
    raw: str
    cached_input_tokens: int = 0
    # Why each rejected attempt was rejected (validation messages only, never the reply's content)
    repair_errors: list[list[str]] | None = None


def schema_instructions(schema: type[BaseModel]) -> str:
    """Appended to the system prompt. Mentions "JSON" explicitly, which DeepSeek's JSON mode requires."""
    return (
        "\n\nRespond with one JSON object only, no prose and no code fences. "
        "It must validate against this JSON Schema:\n"
        + json.dumps(schema.model_json_schema(), ensure_ascii=False, separators=(",", ":"))
    )


def extract_json(text: str) -> Any:
    """Parse the first JSON object or array in `text`, tolerating code fences and surrounding prose."""
    stripped = (text or "").strip()
    if not stripped:
        raise ValueError("The reply was empty.")
    try:
        return json.loads(stripped)
    except ValueError:
        pass
    decoder = json.JSONDecoder()
    for i, ch in enumerate(stripped):
        if ch in "{[":
            try:
                value, _ = decoder.raw_decode(stripped, i)
            except ValueError:
                continue
            return value
    raise ValueError("No JSON object was found in the reply.")


def _validation_messages(exc: ValidationError) -> list[str]:
    out = []
    for err in exc.errors()[:_MAX_ERRORS_SHOWN]:
        loc = ".".join(str(part) for part in err["loc"]) or "(root)"
        out.append(f"{loc}: {err['msg']}")
    return out


def _call(
    llm: Any,
    schema: type[BaseModel],
    system: str,
    messages: list[dict[str, Any]],
    max_tokens: int,
    temperature: float | None,
) -> LLMResponse:
    if hasattr(llm, "complete_structured"):
        return llm.complete_structured(
            system,
            messages,
            schema_name=schema.__name__,
            json_schema=schema.model_json_schema(),
            max_tokens=max_tokens,
            temperature=temperature,
        )
    return llm.complete(system, messages, max_tokens=max_tokens)


def complete_json[T: BaseModel](
    llm: Any,
    schema: type[T],
    system: str,
    messages: Sequence[ChatMessage | dict[str, Any]],
    *,
    max_tokens: int = 2000,
    max_repairs: int = 2,
    temperature: float | None = None,
    schema_placement: str = "system",
) -> StructuredResult[T]:
    convo = [m if isinstance(m, dict) else {"role": m.role, "content": m.content} for m in messages]

    # Offline mode: deterministic fixtures instead of generation
    fixture_for = getattr(llm, "fixture_for", None)
    if not getattr(llm, "available", True) and fixture_for is not None:
        factory = fixture_for(schema)
        if factory is None:
            raise MissingFixtureError(f"No offline fixture is registered for {schema.__name__}.")
        produced = factory(system, convo)
        value = produced if isinstance(produced, schema) else schema.model_validate(produced)
        return StructuredResult(value, 0, 0, 1, value.model_dump_json())

    if schema_placement == "user" and convo and convo[-1]["role"] == "user":
        full_system = system
        convo[-1] = {**convo[-1], "content": convo[-1]["content"] + schema_instructions(schema)}
    else:
        full_system = system + schema_instructions(schema)
    tokens_in = tokens_out = tokens_cached = 0
    raw = ""
    errors: list[str] = []
    rejected: list[list[str]] = []
    for attempt in range(1, max_repairs + 2):
        resp = _call(llm, schema, full_system, convo, max_tokens, temperature)
        tokens_in += resp.input_tokens
        tokens_out += resp.output_tokens
        tokens_cached += resp.cached_input_tokens
        raw = resp.text
        if resp.finish_reason in _TRUNCATED:
            raise TruncatedOutputError(
                f"The {schema.__name__} reply was cut off at {max_tokens} tokens.",
                raw=raw,
                attempts=attempt,
                input_tokens=tokens_in,
                output_tokens=tokens_out,
                cached_input_tokens=tokens_cached,
            )
        try:
            value = schema.model_validate(extract_json(raw))
        except ValidationError as exc:
            errors = _validation_messages(exc)
        except ValueError as exc:
            errors = [str(exc)]
        else:
            return StructuredResult(value, tokens_in, tokens_out, attempt, raw, tokens_cached, rejected or None)
        rejected.append(errors[:3])

        convo = [
            *convo,
            {"role": "assistant", "content": raw or "(empty)"},
            {
                "role": "user",
                "content": "That reply was not valid. Fix these problems and send the whole JSON object again:\n- "
                + "\n- ".join(errors),
            },
        ]

    raise StructuredOutputError(
        f"No valid {schema.__name__} after {max_repairs + 1} attempts.",
        raw=raw,
        errors=errors,
        attempts=max_repairs + 1,
        input_tokens=tokens_in,
        output_tokens=tokens_out,
        cached_input_tokens=tokens_cached,
    )
