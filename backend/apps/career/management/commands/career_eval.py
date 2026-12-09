"""Run the résumé review panel on the synthetic evaluation cases (agent_runtime/career/evals).

    python manage.py career_eval                      # offline: checks the harness, costs nothing
    python manage.py career_eval --real --out docs/evals/career-2026-12-09.json
    python manage.py career_eval --real --cases backend-fit --scoring-runs 3 --no-warm-cache   # ablation

--real uses the configured model; every request counts against LLM_DAILY_SPEND_LIMIT (feature "eval").
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError

from agent_runtime.career.evals.cases import CASES
from agent_runtime.career.evals.run import evaluate
from agent_runtime.harness.core import FREE
from agent_runtime.llm import OfflineLLM
from apps.agent.runtime_factory import get_client, price_table, site_governor


class Command(BaseCommand):
    help = "Evaluate the résumé review panel on synthetic cases."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--real", action="store_true", help="use the configured model (spends money)")
        parser.add_argument("--cases", default="", help="comma-separated case names (default: all)")
        parser.add_argument("--scoring-runs", type=int, default=1)
        parser.add_argument("--no-warm-cache", action="store_true")
        parser.add_argument("--out", default="", help="write the JSON report here")

    def handle(self, *args: Any, **opts: Any) -> None:
        names = {n for n in opts["cases"].split(",") if n}
        cases = [c for c in CASES if not names or c.name in names]
        if names - {c.name for c in cases}:
            raise CommandError(f"Unknown cases: {', '.join(sorted(names - {c.name for c in CASES}))}")
        if opts["real"]:
            llm_for, prices, governor = get_client, price_table(), site_governor()
            models = {p: get_client(p).model for p in ("fast", "strong")}
        else:
            offline = OfflineLLM()
            llm_for, prices, governor, models = (lambda profile: offline), FREE, None, {"all": "offline"}
        report = evaluate(
            llm_for,
            cases=cases,
            prices=prices,
            governor=governor,
            scoring_runs=opts["scoring_runs"],
            warm_cache=not opts["no_warm_cache"],
        )
        report = {
            "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "models": models,
            "scoring_runs": opts["scoring_runs"],
            "warm_cache": not opts["no_warm_cache"],
            **report,
        }
        for r in report["results"]:
            failed = [k for k, ok in r["checks"].items() if not ok]
            self.stdout.write(
                f"{r['case']:<28} {r['status']:<10} fit={r['fit'] or '-':<8} score={r['mean_score'] or '-':<5} "
                f"req={r['requests']:<3} in={r['input_tokens']:<6} cached={r['cached_input_tokens']:<6} "
                f"out={r['output_tokens']:<5} cost={r['cost']:.5f} {r['seconds']:>5.1f}s "
                f"{'ok' if not failed else 'FAILED ' + ','.join(failed)} {r['error']}"
            )
        summary = {k: v for k, v in report.items() if k != "results"}
        self.stdout.write(json.dumps(summary, ensure_ascii=False, indent=2))
        if opts["out"]:
            Path(opts["out"]).parent.mkdir(parents=True, exist_ok=True)
            Path(opts["out"]).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
