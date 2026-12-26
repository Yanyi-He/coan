"""Run the résumé review panel on the golden set (agent_runtime/career/evals).

    python manage.py career_eval                      # offline: checks the harness, costs nothing
    make eval                                         # offline, including tailoring and read-back
    make eval-real                                    # paid, with the judge
    python manage.py career_eval --real --tailor --judge --parallel 6 --out ../docs/evals/career-<date>.json
    python manage.py career_eval --real --cases backend-fit --scoring-runs 3 --no-warm-cache   # ablation
    python manage.py career_eval --real --tailor --preset single       # a tailoring preset
    python manage.py career_eval --real --repeat 10 --cases backend-fit,accountant-newcomer   # stability
    python manage.py career_eval --real --against ../docs/evals/<old>.json --report ../docs/evals/<new>.json

--real uses the configured model; every request counts against LLM_DAILY_SPEND_LIMIT (feature "eval").
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from django.core.management.base import BaseCommand, CommandError
from django.db import connections

from agent_runtime.career.evals import judge, stability
from agent_runtime.career.evals.golden import GOLDEN
from agent_runtime.career.evals.run import Options, in_parallel, run_case, summarise
from agent_runtime.career.presets import PRESETS
from agent_runtime.llm import OfflineLLM
from apps.agent.runtime_factory import get_client, price_table, site_governor


class Command(BaseCommand):
    help = "Evaluate the résumé review panel and the tailored résumé on the golden set."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--real", action="store_true", help="use the configured model (spends money)")
        parser.add_argument("--cases", default="", help="comma-separated case names (default: all)")
        parser.add_argument("--tailor", action="store_true", help="also rewrite each résumé and export it")
        parser.add_argument("--judge", action="store_true", help="also let the judge model read the output")
        parser.add_argument("--preset", default="standard", choices=sorted(PRESETS), help="tailoring preset")
        parser.add_argument("--parallel", type=int, default=1, help="cases run at the same time")
        parser.add_argument("--scoring-runs", type=int, default=1)
        parser.add_argument("--no-warm-cache", action="store_true")
        parser.add_argument("--repeat", type=int, default=0, help="run each case this many times; report agreement")
        parser.add_argument("--against", default="", help="an earlier report whose rewrites to compare with")
        parser.add_argument("--report", default="", help="with --against: compare this report instead of running")
        parser.add_argument("--out", default="", help="write the JSON report here")

    def handle(self, *args: Any, **opts: Any) -> None:
        if opts["repeat"] and opts["repeat"] < 2:
            raise CommandError("--repeat needs at least two runs")
        if opts["repeat"] and any(opts[k] for k in ("tailor", "judge", "report", "against")):
            raise CommandError("--repeat measures the panel only. Run tailoring and comparisons separately.")
        if opts["parallel"] < 1 or opts["scoring_runs"] < 1:
            raise CommandError("--parallel and --scoring-runs must be positive")
        if opts["report"] and not opts["against"]:
            raise CommandError("--report requires --against")
        if opts["against"] and not (opts["report"] or opts["tailor"]):
            raise CommandError("--against requires --report or --tailor")
        if opts["against"] and not opts["real"]:
            raise CommandError("Pairwise comparison requires a real judge. Add --real to enable paid calls.")
        names = {n.strip() for n in opts["cases"].split(",") if n.strip()}
        if unknown := names - {c.name for c in GOLDEN}:
            raise CommandError(f"Unknown cases: {', '.join(sorted(unknown))}")
        cases = [c for c in GOLDEN if not names or c.name in names]
        o = Options(
            **self._model(opts["real"]),
            scoring_runs=opts["scoring_runs"],
            warm_cache=not opts["no_warm_cache"],
            tailoring=opts["tailor"],
            judge=opts["judge"],
            preset=PRESETS[opts["preset"]].inputs(),
            parallel=max(1, opts["parallel"]),
            thread_exit=connections.close_all if opts["parallel"] > 1 else None,
        )
        report: dict[str, Any] = {
            "run_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "mode": "real" if opts["real"] else "offline",
            "models": {p: o.llm_for(p).model for p in ("fast", "strong", "judge")},
        }
        if opts["repeat"]:
            runs = stability.repeat(cases, opts["repeat"], o)
            report |= {
                "repeat": opts["repeat"],
                "stability": runs,
                "failed_cases": [
                    r["case"]
                    for r in runs
                    if r["runs"] != f"{opts['repeat']}/{opts['repeat']}"
                    or not r["dimensions_compared"]
                    or r["dimensions_missing"]
                    or r["code_scores_repeat"] is False
                    or not r["writing_identical"]
                ],
            }
        elif opts["report"]:
            report |= json.loads(Path(opts["report"]).read_text())
        else:
            report |= {"scoring_runs": o.scoring_runs, "warm_cache": o.warm_cache, "preset": opts["preset"]}
            report |= summarise(in_parallel(lambda case: run_case(case, o), cases, o))
            self._lines(report["results"])
        if opts["against"]:
            old = json.loads(Path(opts["against"]).read_text())
            report["against"] = {"report": Path(opts["against"]).name, **judge.compare(old, report, cases, o)}
            report["comparison_included_cost"] = round(report.get("total_cost", 0) + report["against"]["cost"], 6)
        shown = {k: v for k, v in report.items() if k != "results"}
        self.stdout.write(json.dumps(shown, ensure_ascii=False, indent=2))
        if opts["out"]:
            Path(opts["out"]).parent.mkdir(parents=True, exist_ok=True)
            Path(opts["out"]).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
        if report.get("failed_cases") and not opts["report"]:
            raise CommandError("Run or required check failed for " + ", ".join(report["failed_cases"]))

    def _model(self, real: bool) -> dict[str, Any]:
        if real:
            if not get_client("strong").available:
                raise CommandError("--real requires a configured model. Offline results cannot measure a provider.")
            return {"llm_for": get_client, "prices": price_table(), "governor": site_governor()}
        offline = OfflineLLM()
        return {"llm_for": lambda profile: offline}

    def _lines(self, results: list[dict[str, Any]]) -> None:
        for r in results:
            failed = [k for k, ok in r["checks"].items() if not ok]
            if r["status"] != "succeeded":
                failed.append(r["status"])
            self.stdout.write(
                f"{r['case']:<30} {r['status']:<10} fit={r['fit'] or '-':<8} score={r['mean_score'] or '-':<5} "
                f"req={r['requests']:<3} in={r['input_tokens']:<6} cached={r['cached_input_tokens']:<6} "
                f"out={r['output_tokens']:<5} cost={r['cost']:.5f} {r['seconds']:>5.1f}s "
                f"{'ok' if not failed else 'check ' + ','.join(failed)} {r['error']}"
            )
            if t := r["tailoring"]:
                wrong = [k for k, ok in t["checks"].items() if not ok]
                if t["status"] != "succeeded":
                    wrong.append(t["status"])
                self.stdout.write(
                    f"{'':<30} tailored: offered={t['offered']} first_pass={t['first_pass']}/{t['checked']} "
                    f"rounds={t['rounds']} ({t['stop']}) ats={t['ats_before']:.2f}->{t['ats_after']:.2f} "
                    f"cost={t['cost']:.5f} {t['seconds']:.1f}s "
                    f"{'ok' if not wrong else 'check ' + ','.join(wrong)} {t['error']} {'; '.join(t['notes'])}"
                )
