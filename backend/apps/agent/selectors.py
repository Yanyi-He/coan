from __future__ import annotations

from typing import Any

import numpy as np
from django.conf import settings
from django.db.models import Avg, Count, Q

from agent_runtime.ope import LoggedStep, evaluate_policy, greedy
from agent_runtime.policy import ARMS

from .models import AgentTurn
from .runtime_factory import get_policy


def logged_steps(limit: int = 20_000) -> list[LoggedStep]:
    rows = (
        AgentTurn.objects.filter(reward__isnull=False)
        .order_by("-created_at")
        .values_list("features", "arm", "propensity", "reward")[:limit]
    )
    return [LoggedStep(np.asarray(f, dtype=float), a, p, r) for f, a, p, r in rows if len(f) == 16]


def insights() -> dict[str, Any]:
    """Aggregate, anonymous view of how the assistant is learning (shown on the assistant page)."""
    per_arm = {
        row["arm"]: {
            "turns": row["n"],
            "avg_reward": round(row["avg"] or 0, 3),
            "thumbs_up": row["up"],
            "thumbs_down": row["down"],
        }
        for row in AgentTurn.objects.values("arm").annotate(
            n=Count("id"), avg=Avg("reward"), up=Count("id", filter=Q(rating=1)), down=Count("id", filter=Q(rating=-1))
        )
    }
    policy = get_policy()
    data: dict[str, Any] = {
        "policy": {"name": policy.name, "version": policy.version, "updates": policy.n_updates},
        "arms": {
            arm: per_arm.get(arm, {"turns": 0, "avg_reward": 0, "thumbs_up": 0, "thumbs_down": 0}) for arm in ARMS
        },
        "turns": sum(v["turns"] for v in per_arm.values()),
    }
    logs = logged_steps(5000)
    if len(logs) >= 50:
        est = evaluate_policy(logs, greedy(policy.expected_rewards), arms=ARMS, bootstrap=200)
        data["ope"] = {
            "greedy_dr": round(est.dr, 3),
            "ci95": [round(v, 3) for v in est.dr_ci95],
            "logged_mean": round(float(np.mean([s.reward for s in logs])), 3),
            "ess": round(est.effective_sample_size, 1),
            "n": est.n,
        }
    data["critic_threshold"] = settings.AGENT["CRITIC_THRESHOLD"]
    return data
