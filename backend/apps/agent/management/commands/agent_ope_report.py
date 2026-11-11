"""Compare candidate strategy policies offline before switching AGENT_POLICY.

python manage.py agent_ope_report
"""

from __future__ import annotations

from typing import Any

import numpy as np
from django.core.management.base import BaseCommand

from agent_runtime.ope import evaluate_policy, greedy
from agent_runtime.policy import ARMS, POLICIES
from apps.agent.selectors import logged_steps


class Command(BaseCommand):
    help = "Off-policy evaluation (IPS / SNIPS / DR) of candidate policies on logged agent turns."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--limit", type=int, default=20000)
        parser.add_argument("--train-frac", type=float, default=0.7)

    def handle(self, *args: Any, **opts: Any) -> None:
        logs = logged_steps(opts["limit"])[::-1]  # chronological
        if len(logs) < 50:
            self.stdout.write(self.style.WARNING(f"Only {len(logs)} rewarded turns — need at least 50."))
            return
        split = int(len(logs) * opts["train_frac"])
        train, test = logs[:split], logs[split:]
        self.stdout.write(
            f"Logged mean reward (behaviour policy, test split): "
            f"{np.mean([s.reward for s in test]):.3f}  n={len(test)}\n"
        )
        self.stdout.write(f"{'policy':<28}{'IPS':>8}{'SNIPS':>8}{'DR':>8}   95% CI (DR)        ESS")

        candidates: dict[str, Any] = {}
        for name, cls in POLICIES.items():
            policy = cls()
            for s in train:  # replay on the train split (unbiased only for logged actions)
                policy.update(s.x, s.arm, s.reward)
            candidates[f"{name} (greedy)"] = greedy(policy.expected_rewards)
            candidates[f"{name} (stochastic)"] = policy.action_probs
        for arm in ARMS:
            candidates[f"always {arm}"] = (lambda a: lambda x: {b: float(b == a) for b in ARMS})(arm)

        for label, target in candidates.items():
            est = evaluate_policy(test, target, arms=ARMS)
            lo, hi = est.dr_ci95
            self.stdout.write(
                f"{label:<28}{est.ips:>8.3f}{est.snips:>8.3f}{est.dr:>8.3f}   "
                f"[{lo:.3f}, {hi:.3f}]   {est.effective_sample_size:>7.1f}"
            )
