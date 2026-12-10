from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

Role = Literal["user", "assistant"]


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str


@dataclass(frozen=True)
class Document:
    slug: str
    title: str
    body: str
    topic: str
    lang: str
    source_url: str = ""


@dataclass(frozen=True)
class Passage:
    id: str
    doc_slug: str
    title: str
    text: str
    topic: str
    lang: str
    source_url: str = ""


@dataclass
class ScoredPassage:
    passage: Passage
    score: float


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class LLMResponse:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0  # every prompt token, cached or not
    output_tokens: int = 0
    # Why generation stopped, normalised: "stop", "length" (hit max_tokens), "tool_calls" or "" if unknown
    finish_reason: str = ""
    # Prompt tokens the provider served from its prompt cache (billed at the cached rate); part of input_tokens
    cached_input_tokens: int = 0


@dataclass
class UserContext:
    """What the agent may know about the member (never contact details)."""

    lang: str = "en"
    province: str = ""
    city: str = ""
    arrived_year: int | None = None
    turn_index: int = 0


@dataclass
class AgentEvent:
    type: Literal["plan", "subquestions", "retrieval", "tool", "token", "replace", "citations", "done", "error"]
    data: dict[str, Any]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Citation:
    n: int
    title: str
    url: str
    doc_slug: str


@dataclass
class TurnResult:
    query: str
    answer: str
    arm: str
    propensity: float
    action_probs: dict[str, float]
    features: list[float]
    citations: list[Citation]
    steps: list[dict[str, Any]]
    critic: dict[str, float]
    revised: bool
    latency_ms: int
    input_tokens: int
    output_tokens: int
    policy_name: str
    policy_version: int
