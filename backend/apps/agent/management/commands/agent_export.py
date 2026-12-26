"""Export logged turns for offline learning.

python manage.py agent_export --format bandit > bandit.jsonl
python manage.py agent_export --format dpo    > preferences.jsonl
python manage.py agent_export --kind resume_panel > tailoring.jsonl   # only runs whose member agreed; no text
"""

from __future__ import annotations

import json
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from agent_runtime.dpo import LoggedTurn, preference_pairs
from apps.agent.models import AgentTurn
from apps.career import learning


class Command(BaseCommand):
    help = "Export agent trajectories as bandit logs or DPO preference pairs (JSONL)."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--kind", choices=["strategy", "resume_panel"], default="strategy")
        parser.add_argument("--format", choices=["bandit", "dpo"], default="bandit")

    def handle(self, *args: Any, **opts: Any) -> None:
        if opts["kind"] == "resume_panel":
            if opts["format"] != "bandit":
                raise CommandError("Tailoring runs are kept as numbers only: there is no text for preference pairs.")
            for record in learning.records():
                self.stdout.write(json.dumps(record, ensure_ascii=False))
            return
        turns = AgentTurn.objects.filter(reward__isnull=False).select_related("session").order_by("id")
        if opts["format"] == "bandit":
            for t in turns.iterator():
                self.stdout.write(
                    json.dumps(
                        {
                            "id": t.id,
                            "x": t.features,
                            "arm": t.arm,
                            "propensity": t.propensity,
                            "reward": t.reward,
                            "policy": t.policy_name,
                            "policy_version": t.policy_version,
                            "steps": t.steps,
                        },
                        ensure_ascii=False,
                    )
                )
            return
        logged = (LoggedTurn(t.id, t.query, t.answer, t.reward, t.session.lang) for t in turns.iterator())
        for pair in preference_pairs(logged):
            self.stdout.write(json.dumps(pair, ensure_ascii=False))
