"""Stage machine for long-running agent runs (docs/AGENT-PLATFORM.md §5).

Pure Python, no Django. A run is a list of named stages; each stage reads the artifacts of the
stages before it and returns one validated pydantic artifact, which the store saves before the
next stage starts. Re-entering a run skips the stages whose artifacts are already saved.
Every model request goes through agent_runtime.gateway (budget, deadline, retries, cost).
"""

from .core import (
    AwaitUser,
    Budget,
    BudgetExceeded,
    MemoryStore,
    ModelUnavailable,
    Outcome,
    RunContext,
    RunStore,
    SharedContext,
    Stage,
    StageFailed,
    execute,
    prompt_id,
)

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
    "prompt_id",
]
