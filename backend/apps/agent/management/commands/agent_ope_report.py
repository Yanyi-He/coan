"""Compare candidate policies offline before switching one on.

python manage.py agent_ope_report                       # the assistant's answering strategies (AGENT_POLICY)
python manage.py agent_ope_report --kind resume_panel   # the tailoring presets (CAREER_TAILORING_POLICY)
"""

from __future__ import annotations

from typing import Any

import numpy as np
from django.core.management.base import BaseCommand

from agent_runtime.career.presets import SPACE as TAILORING
from agent_runtime.ope import LoggedStep, evaluate_policy, greedy
from agent_runtime.policy import LEARNING, STRATEGY, Space, build_policy
from apps.agent.selectors import logged_steps
from apps.career import learning

MIN_LOGS = 50


class Command(BaseCommand):
    help = "Off-policy evaluation (IPS / SNIPS / DR) of candidate policies on logged decisions."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--kind", choices=["strategy", "resume_panel"], default="strategy")
        parser.add_argument("--limit", type=int, default=20000)
        parser.add_argument("--train-frac", type=float, default=0.7)

    def _logs(self, kind: str, limit: int) -> tuple[Space, list[LoggedStep]]:
        """Oldest first."""
        if kind == "resume_panel":
            return TAILORING, learning.logged_steps()[-limit:]
        return STRATEGY, logged_steps(limit)[::-1]

    def handle(self, *args: Any, **opts: Any) -> None:
        space, logs = self._logs(opts["kind"], opts["limit"])
        if len(logs) < MIN_LOGS:
            self.stdout.write(self.style.WARNING(f"Only {len(logs)} rewarded decisions — need at least {MIN_LOGS}."))
            return
        split = int(len(logs) * opts["train_frac"])
        train, test = logs[:split], logs[split:]
        self.stdout.write(
            f"Logged mean reward (behaviour policy, test split): "
            f"{np.mean([s.reward for s in test]):.3f}  n={len(test)}\n"
        )
        self.stdout.write(f"{'policy':<28}{'IPS':>8}{'SNIPS':>8}{'DR':>8}   95% CI (DR)        ESS")

        candidates: dict[str, Any] = {}
        for name in LEARNING:
            policy = build_policy(name, space=space)
            for s in train:  # replay on the train split (unbiased only for logged actions)
                policy.update(s.x, s.arm, s.reward)
            candidates[f"{name} (greedy)"] = greedy(policy.expected_rewards)
            candidates[f"{name} (stochastic)"] = policy.action_probs
        for arm in space.arms:
            candidates[f"always {arm}"] = (lambda a: lambda x: {b: float(b == a) for b in space.arms})(arm)

        for label, target in candidates.items():
            est = evaluate_policy(test, target, arms=space.arms)
            lo, hi = est.dr_ci95
            self.stdout.write(
                f"{label:<28}{est.ips:>8.3f}{est.snips:>8.3f}{est.dr:>8.3f}   "
                f"[{lo:.3f}, {hi:.3f}]   {est.effective_sample_size:>7.1f}"
            )
