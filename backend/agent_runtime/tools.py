"""Tool registry. Implementations are injected by the host app (Django) as plain callables."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from .llm import ToolSpec

ToolFn = Callable[..., list[dict[str, Any]]]


@dataclass
class Tool:
    spec: ToolSpec
    fn: ToolFn

    def run(self, **kwargs: Any) -> list[dict[str, Any]]:
        try:
            return self.fn(**kwargs)[:5]
        except Exception as exc:
            return [{"error": type(exc).__name__}]


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, name: str, description: str, parameters: dict[str, Any], fn: ToolFn) -> None:
        self._tools[name] = Tool(ToolSpec(name, description, parameters), fn)

    def specs(self) -> list[ToolSpec]:
        return [t.spec for t in self._tools.values()]

    def has(self, name: str) -> bool:
        return name in self._tools

    def call(self, name: str, arguments: dict[str, Any]) -> list[dict[str, Any]]:
        tool = self._tools.get(name)
        return tool.run(**arguments) if tool else [{"error": "unknown_tool"}]

    @staticmethod
    def render(results: list[dict[str, Any]]) -> str:
        return json.dumps(results, ensure_ascii=False, default=str)


QUERY_PARAM = {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}
TOPIC_PARAM = {"type": "object", "properties": {"topic": {"type": "string"}}, "required": ["topic"]}

TOOL_DESCRIPTIONS = {
    "search_events": "Find upcoming COAN events (workshops, info sessions, meetups) relevant to a topic.",
    "search_forum": "Find COAN forum discussions where members shared experience on a topic.",
    "find_mentors": "Find open COAN mentors who can help with a topic such as resume, housing or tax.",
}

# Which tools to call without a tool-using model, by detected intent.
INTENT_TOOLS: dict[str, list[tuple[str, dict[str, str]]]] = {
    "employment": [("search_events", {"query": "career"}), ("find_mentors", {"topic": "job_search"})],
    "housing": [("search_forum", {"query": "rent"}), ("find_mentors", {"topic": "housing"})],
    "daily_life": [("search_events", {"query": "newcomer"}), ("search_forum", {"query": "newcomer"})],
    "education": [("search_events", {"query": "school"})],
    "tax": [("search_events", {"query": "tax"})],
    "banking": [("find_mentors", {"topic": "banking_credit"})],
}
