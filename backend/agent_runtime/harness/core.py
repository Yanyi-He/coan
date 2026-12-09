"""Run context, budget, store interface and the executor."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import BaseModel

from ..structured import StructuredOutputError, complete_json
from ..types import ChatMessage


class BudgetExceeded(RuntimeError):
    """A run used up its calls, tokens or time. Completed artifacts are kept."""

    def __init__(self, what: str) -> None:
        super().__init__(f"The run exceeded its {what} budget.")
        self.what = what


class StageFailed(RuntimeError):
    """A stage could not produce a valid artifact. `code` is stable and shown to the member."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


@dataclass
class Budget:
    """Per-run limits. Thread-safe: reviewers call models in parallel."""

    max_calls: int = 40
    max_tokens: int = 200_000
    max_seconds: float = 480.0
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    started: float = field(default_factory=time.monotonic)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @property
    def remaining_seconds(self) -> float:
        return self.max_seconds - (time.monotonic() - self.started)

    def check(self) -> None:
        if self.remaining_seconds <= 0:
            raise BudgetExceeded("time")
        if self.input_tokens + self.output_tokens >= self.max_tokens:
            raise BudgetExceeded("token")

    def reserve(self) -> None:
        """Called before every model call; counts the call even if it later fails."""
        with self._lock:
            self.check()
            if self.calls >= self.max_calls:
                raise BudgetExceeded("call")
            self.calls += 1

    def record(self, input_tokens: int, output_tokens: int) -> None:
        with self._lock:
            self.input_tokens += input_tokens
            self.output_tokens += output_tokens

    def usage(self) -> dict[str, int]:
        return {"calls": self.calls, "input_tokens": self.input_tokens, "output_tokens": self.output_tokens}


@dataclass
class AwaitUser:
    """Returned by a stage that needs the member's decision. The run pauses; nothing is saved for this stage."""

    reason: str
    payload: dict[str, Any] = field(default_factory=dict)


class RunStore(Protocol):
    """Persistence for one run. apps.career implements it with the ORM; tests use MemoryStore."""

    def load_artifacts(self) -> dict[str, dict[str, Any]]: ...
    def save_artifact(self, stage: str, artifact: dict[str, Any]) -> None: ...
    def emit(self, type: str, payload: dict[str, Any]) -> None: ...
    def record_usage(self, row: dict[str, Any]) -> None: ...


class MemoryStore:
    def __init__(self) -> None:
        self.artifacts: dict[str, dict[str, Any]] = {}
        self.events: list[tuple[str, dict[str, Any]]] = []
        self.usage: list[dict[str, Any]] = []
        self._lock = threading.Lock()

    def load_artifacts(self) -> dict[str, dict[str, Any]]:
        return dict(self.artifacts)

    def save_artifact(self, stage: str, artifact: dict[str, Any]) -> None:
        self.artifacts[stage] = artifact

    def emit(self, type: str, payload: dict[str, Any]) -> None:
        with self._lock:
            self.events.append((type, payload))

    def record_usage(self, row: dict[str, Any]) -> None:
        with self._lock:
            self.usage.append(row)


@dataclass
class RunContext:
    store: RunStore
    llm_for: Callable[[str], Any]  # profile (fast / strong / judge) -> LLM
    budget: Budget
    lang: str = "en"
    inputs: Mapping[str, Any] = field(default_factory=dict)  # JSON-serialisable run inputs
    resources: Mapping[str, Any] = field(default_factory=dict)  # callables, e.g. reading the upload
    artifacts: dict[str, BaseModel] = field(default_factory=dict)
    stage: str = ""

    def emit(self, type: str, payload: dict[str, Any] | None = None) -> None:
        self.store.emit(type, payload or {})

    def call_json[T: BaseModel](
        self,
        schema: type[T],
        system: str,
        user: str,
        *,
        profile: str,
        agent: str,
        max_tokens: int = 2000,
        temperature: float | None = None,
        max_repairs: int = 2,
    ) -> T:
        """One traced, budgeted structured call. Usage is recorded whether it succeeds or not."""
        self.budget.reserve()
        llm = self.llm_for(profile)
        started = time.monotonic()
        row: dict[str, Any] = {
            "stage": self.stage,
            "agent": agent,
            "profile": profile,
            "model": getattr(llm, "model", getattr(llm, "name", "unknown")),
        }
        try:
            result = complete_json(
                llm,
                schema,
                system,
                [ChatMessage("user", user)],
                max_tokens=max_tokens,
                max_repairs=max_repairs,
                temperature=temperature,
            )
        except StructuredOutputError as exc:
            self.budget.record(exc.input_tokens, exc.output_tokens)
            row.update(input_tokens=exc.input_tokens, output_tokens=exc.output_tokens, attempts=exc.attempts, ok=False)
            row["latency_ms"] = int((time.monotonic() - started) * 1000)
            self.store.record_usage(row)
            raise
        self.budget.record(result.input_tokens, result.output_tokens)
        row.update(
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
            attempts=result.attempts,
            ok=True,
            latency_ms=int((time.monotonic() - started) * 1000),
        )
        self.store.record_usage(row)
        return result.value


@dataclass(frozen=True)
class Stage:
    name: str
    output: type[BaseModel]
    fn: Callable[[RunContext], BaseModel | AwaitUser]


@dataclass
class Outcome:
    status: str  # succeeded | awaiting_user
    reason: str = ""
    payload: dict[str, Any] = field(default_factory=dict)


def execute(ctx: RunContext, stages: Sequence[Stage]) -> Outcome:
    """Run every stage that has no saved artifact yet, in order.

    Raises BudgetExceeded or StageFailed; the caller turns them into a failed run. Artifacts of
    completed stages stay saved, so a retry continues from the first stage that did not finish.
    """
    saved = ctx.store.load_artifacts()
    for stage in stages:
        if stage.name in saved:
            ctx.artifacts[stage.name] = stage.output.model_validate(saved[stage.name])
            continue
        ctx.stage = stage.name
        ctx.budget.check()
        ctx.emit("stage.started", {"name": stage.name})
        result = stage.fn(ctx)
        if isinstance(result, AwaitUser):
            ctx.emit("run.awaiting_user", {"reason": result.reason, **result.payload})
            return Outcome("awaiting_user", result.reason, result.payload)
        if not isinstance(result, stage.output):
            raise TypeError(f"Stage {stage.name} returned {type(result).__name__}, expected {stage.output.__name__}")
        ctx.store.save_artifact(stage.name, result.model_dump(mode="json"))
        ctx.artifacts[stage.name] = result
        ctx.emit("stage.completed", {"name": stage.name})
        ctx.emit("usage", ctx.budget.usage())
    return Outcome("succeeded")
