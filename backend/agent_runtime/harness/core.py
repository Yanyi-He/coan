"""Run context, store interface and the executor."""

from __future__ import annotations

import hashlib
import threading
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import BaseModel

from ..gateway import Budget, BudgetExceeded, Meter, MeteredLLM, ModelUnavailable, Price, PriceTable, SpendGovernor
from ..structured import StructuredOutputError, complete_json

__all__ = [
    "AwaitUser",
    "Budget",
    "BudgetExceeded",
    "MemoryStore",
    "ModelUnavailable",
    "Outcome",
    "RunContext",
    "RunStore",
    "SharedContext",
    "Stage",
    "StageFailed",
    "execute",
]

FREE = PriceTable({}, Price(0.0, 0.0, 0.0))
WARM_MAX_TOKENS = 8


class StageFailed(RuntimeError):
    """A stage could not produce a valid artifact. `code` is stable and shown to the member."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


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
class SharedContext:
    """Opening turns that several calls of one run send word for word: [system, user content, assistant ack].

    Providers with prefix caching (DeepSeek, OpenAI) bill a repeated prefix at the cached rate, often a
    fiftieth of the normal one. A prefix is cached only after a request that carries it has been
    processed, and only for the model that processed it, so calls that start together all miss. Before a
    fan-out, RunContext.warm sends one tiny request ending at the shared part, unless an earlier call of
    the run already sent these turns to the same model. The ack keeps later calls a plain continuation.
    """

    system: str
    content: str
    ack: str = "Ready."
    sent_to: set[str] = field(default_factory=set, compare=False)  # models that have seen these turns

    def turns(self) -> list[dict[str, str]]:
        return [{"role": "user", "content": self.content}, {"role": "assistant", "content": self.ack}]


def prompt_id(system: str, task: str) -> str:
    """Identifies the instructions of a call (never member data), so usage and evals can compare prompt versions."""
    return hashlib.sha256(f"{system}\x1f{task}".encode()).hexdigest()[:12]


@dataclass
class RunContext:
    store: RunStore
    llm_for: Callable[[str], Any]  # profile (fast / strong / judge) -> model client
    budget: Budget
    lang: str = "en"
    inputs: Mapping[str, Any] = field(default_factory=dict)  # JSON-serialisable run inputs
    resources: Mapping[str, Any] = field(default_factory=dict)  # callables, e.g. reading the upload
    artifacts: dict[str, BaseModel] = field(default_factory=dict)
    stage: str = ""
    prices: PriceTable = FREE
    governor: SpendGovernor | None = None  # site-wide daily spend cap, shared with every other feature
    feature: str = "run"
    # Called at the end of every worker thread a stage starts (Django closes the thread's DB connection).
    thread_exit: Callable[[], None] | None = None
    _meter: Meter | None = field(default=None, repr=False)
    _clients: dict[str, MeteredLLM] = field(default_factory=dict, repr=False)
    _shared: dict[str, SharedContext] = field(default_factory=dict, repr=False)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    @property
    def meter(self) -> Meter:
        if self._meter is None:
            self._meter = Meter(prices=self.prices, budget=self.budget, governor=self.governor, feature=self.feature)
        return self._meter

    def emit(self, type: str, payload: dict[str, Any] | None = None) -> None:
        self.store.emit(type, payload or {})

    def llm(self, profile: str) -> MeteredLLM:
        with self._lock:
            if profile not in self._clients:
                self._clients[profile] = MeteredLLM(self.llm_for(profile), self.meter)
            return self._clients[profile]

    def in_thread[R](self, fn: Callable[..., R], *args: Any) -> R:
        """Run `fn` in a pool thread, then let the host clean up that thread's resources."""
        try:
            return fn(*args)
        finally:
            if self.thread_exit is not None:
                self.thread_exit()

    def shared(self, key: str, system: str, content: str) -> SharedContext:
        """The run's shared opening turns for `key`, built once (see SharedContext)."""
        with self._lock:
            existing = self._shared.get(key)
            if existing is None:
                existing = self._shared[key] = SharedContext(system, content)
            return existing

    def warm(self, shared: SharedContext, *, profile: str) -> None:
        """Call before requests fan out on `shared` (inputs["warm_cache"] only). Unless a request of this
        run has already sent these turns to the profile's model, send one that ends where they end, with
        an 8-token reply, so the parallel requests find the prefix cached. In the panel the gap analysis
        usually sends them first, and then this sends nothing (docs/AGENT-PLATFORM.md §7.10)."""
        if not self.inputs.get("warm_cache"):
            return
        client = self.llm(profile)
        with self._lock:
            if client.model in shared.sent_to or not client.available:
                return
            started = time.monotonic()
            try:
                client.begin_usage()
                resp = client.complete(
                    shared.system, [{"role": "user", "content": shared.content}], max_tokens=WARM_MAX_TOKENS
                )
            except (ModelUnavailable, OSError) as exc:  # warming is an optimisation; the run goes on
                self.emit("cache.warm_failed", {"error": type(exc).__name__})
                return
            shared.ack = resp.text or shared.ack
            shared.sent_to.add(client.model)
        self._usage_row(
            "cache.warm",
            profile,
            client,
            started,
            tokens=(resp.input_tokens, resp.cached_input_tokens, resp.output_tokens),
            attempts=1,
            ok=True,
            pid=prompt_id(shared.system, ""),
        )

    def call_json[T: BaseModel](
        self,
        schema: type[T],
        system: str,
        task: str,
        *,
        data: str = "",
        context: SharedContext | None = None,
        profile: str,
        agent: str,
        max_tokens: int = 2000,
        temperature: float | None = None,
        max_repairs: int = 2,
    ) -> T:
        """One traced, budgeted structured call.

        Messages: the shared turns (when `context` is given), then one user message with `data`, the
        `task` instructions and the schema. Every request it sends, repairs included, is reserved and
        settled by the run's meter; one usage row records the call whether it succeeds or not.
        """
        if context is not None and context.system != system:
            raise ValueError("A call that uses shared turns must use the shared system prompt.")
        llm = self.llm(profile)
        body = f"{data}\n\n{task}" if data and task else data or task
        messages = [*(context.turns() if context else []), {"role": "user", "content": body}]
        started = time.monotonic()
        pid = prompt_id(system, task)
        llm.begin_usage()
        try:
            result = complete_json(
                llm,
                schema,
                system,
                messages,
                max_tokens=max_tokens,
                max_repairs=max_repairs,
                temperature=temperature,
                schema_placement="user",
            )
        except StructuredOutputError as exc:
            if context is not None:
                context.sent_to.add(llm.model)
            self._usage_row(
                agent,
                profile,
                llm,
                started,
                tokens=(exc.input_tokens, exc.cached_input_tokens, exc.output_tokens),
                attempts=exc.attempts,
                ok=False,
                pid=pid,
                errors=[exc.errors[:3]],
            )
            raise
        if context is not None:
            context.sent_to.add(llm.model)
        self._usage_row(
            agent,
            profile,
            llm,
            started,
            tokens=(result.input_tokens, result.cached_input_tokens, result.output_tokens),
            attempts=result.attempts,
            ok=True,
            pid=pid,
            errors=result.repair_errors,
        )
        return result.value

    def _usage_row(
        self,
        agent: str,
        profile: str,
        llm: MeteredLLM,
        started: float,
        *,
        tokens: tuple[int, int, int],
        attempts: int,
        ok: bool,
        pid: str,
        errors: list[list[str]] | None = None,
    ) -> None:
        input_tokens, cached_input_tokens, output_tokens = tokens
        latency = time.monotonic() - started
        model, cost = llm.billing() or (llm.model, self.prices.for_model(llm.model).cost(*tokens))
        row: dict[str, Any] = {
            "at": int((time.time() - latency) * 1000),  # when the call began, ms since 1970
            "stage": self.stage,
            "agent": agent,
            "profile": profile,
            "model": model,
            "prompt": pid,
            "input_tokens": input_tokens,
            "cached_input_tokens": cached_input_tokens,
            "output_tokens": output_tokens,
            "cost": round(cost, 6),
            "attempts": attempts,
            "ok": ok,
            "latency_ms": int(latency * 1000),
        }
        if errors:
            row["repair_errors"] = [[e[:160] for e in errs] for errs in errors]
        self.store.record_usage(row)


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

    Raises BudgetExceeded, ModelUnavailable or StageFailed; the caller turns them into a failed run.
    Artifacts of completed stages stay saved, so a retry continues from the first stage that did not
    finish, and the budget it was given carries over what earlier segments spent.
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
