"""Structured-output schemas used by the settlement agent."""

from __future__ import annotations

from pydantic import BaseModel, Field

from .llm import OfflineLLM, _last_user, split_subquestions


class SubQuestions(BaseModel):
    subquestions: list[str] = Field(default_factory=list, max_length=6)


def _offline_subquestions(system: str, messages: list) -> dict:
    return {"subquestions": split_subquestions(_last_user(messages))}


OfflineLLM.register_fixture(SubQuestions, _offline_subquestions)
