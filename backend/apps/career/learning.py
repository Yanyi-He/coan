"""Which tailoring preset a run uses, and what is learned from how the member decided
(agent_runtime/career/presets.py, docs/AGENT-PLATFORM.md §10).

`choose` records the preset together with the probability it had, which off-policy evaluation needs later.
`learn` updates one row of statistics once the member has decided, only for runs whose member ticked the
improvement box, and again if they change their decisions. Every policy reads the same statistics, so the
site can start with "uniform" and later switch to one that learns without starting over.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from typing import Any

import numpy as np
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from agent_runtime.career.presets import DEFAULT, PRESETS, SPACE, Preset, features
from agent_runtime.ope import LoggedStep
from agent_runtime.policy import POLICIES, build_policy
from apps.agent.models import BanditState

from . import services
from .models import ResumeReview, ReviewOutcome

log = logging.getLogger(__name__)


def preset_of(review: ResumeReview) -> Preset:
    """Runs from before presets existed, and presets since removed, count as the default."""
    choice = (review.inputs or {}).get("choice") or {}
    return PRESETS.get(choice.get("preset", DEFAULT), PRESETS[DEFAULT])


def policy(name: str, state: dict[str, Any] | None) -> Any:
    """A policy over the shared statistics; its own settings are the defaults of its class."""
    return build_policy(name, {**state, "name": name, "params": {}} if state else None, SPACE)


def choose(review: ResumeReview, *, facts: int) -> dict[str, Any]:
    a = services.artifacts_of(review)
    x = features(a["intake"], a["analyze_jd"], a["gap"], a["fit"], lang=review.lang, facts=facts).round(4)
    name = settings.CAREER_TAILORING["POLICY"]
    if name in PRESETS:
        return {"preset": name, "propensity": 1.0, "policy": "pinned", "version": 0, "x": x.tolist()}
    row = BanditState.objects.filter(policy_name=SPACE.name).first()
    chosen = policy(name, row.state if row else None)
    decision = chosen.select(x)
    return {
        "preset": decision.arm,
        "propensity": decision.propensity,
        "policy": name,
        "version": chosen.version,
        "x": x.tolist(),
    }


def learns_from(review: ResumeReview) -> bool:
    return bool(
        review.allow_improvement
        and not review.is_sample
        and review.reward
        and public_choice(review.inputs.get("choice") or {})
    )


def learn(review_id: str) -> bool:
    """Idempotent: the reward last applied is kept with the review, and only a difference is applied."""
    with transaction.atomic():
        review = ResumeReview.objects.select_for_update().filter(pk=review_id).first()
        if review is None or not learns_from(review):
            return False
        choice, value = review.inputs["choice"], review.reward["value"]
        before = choice.get("learned")
        if before == value or choice["preset"] not in PRESETS or len(choice["x"]) != SPACE.dim:
            return False
        row, _ = BanditState.objects.select_for_update().get_or_create(policy_name=SPACE.name)
        stats = policy("uniform", row.state or None)
        x = np.asarray(choice["x"], dtype=float)
        if before is None:
            stats.update(x, choice["preset"], value)
        else:
            stats.revise(x, choice["preset"], before, value)
        row.state, row.version = stats.to_state(), stats.version
        row.save(update_fields=["state", "version", "updated_at"])
        review.inputs = {**review.inputs, "choice": {**choice, "learned": value}}
        review.save(update_fields=["inputs"])
    log.info("career.learned", extra={"preset": choice["preset"], "reward": value, "version": row.version})
    return True


def public_choice(choice: dict[str, Any]) -> dict[str, Any]:
    """Allowlist the policy decision in both the archive and the JSONL export. Never include input text."""
    if not choice:
        return {}
    x = choice.get("x")
    propensity = choice.get("propensity")
    if (
        choice.get("preset") not in PRESETS
        or choice.get("policy") not in (*POLICIES, "pinned")
        or not isinstance(choice.get("version"), int)
        or not isinstance(propensity, (float, int))
        or not 0 < propensity <= 1
        or not isinstance(x, list)
        or len(x) != SPACE.dim
        or not all(isinstance(v, (float, int)) and 0 <= v <= 1 for v in x)
    ):
        return {}
    return {key: choice[key] for key in ("x", "preset", "policy", "version", "propensity")}


def records() -> Iterator[dict[str, Any]]:
    """Every run that may be learned from, oldest first: the kept outcomes of expired reviews, then the reviews
    that are still here. Numbers only."""
    archived = ReviewOutcome.objects.filter(reward__isnull=False).only("config", "reward", "rating", "month")
    for o in archived.order_by("month", "pk").iterator():
        if choice := public_choice((o.config or {}).get("choice") or {}):
            yield {**choice, "reward": o.reward, "rating": o.rating, "month": f"{o.month:%Y-%m}"}
    live = ResumeReview.objects.filter(allow_improvement=True, is_sample=False).exclude(reward={})
    for r in live.only("inputs", "reward", "rating", "created_at").order_by("created_at").iterator():
        if choice := public_choice(r.inputs.get("choice") or {}):
            yield {
                **choice,
                "reward": r.reward["value"],
                "rating": r.rating,
                "month": f"{timezone.localtime(r.created_at):%Y-%m}",
            }


def logged_steps() -> list[LoggedStep]:
    """Runs with a pinned preset are left out: they were never a choice, so they say nothing about the others."""
    return [
        LoggedStep(np.asarray(r["x"], dtype=float), r["preset"], r["propensity"], r["reward"])
        for r in records()
        if r["policy"] != "pinned"
    ]
