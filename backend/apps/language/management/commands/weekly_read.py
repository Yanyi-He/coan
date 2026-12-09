from __future__ import annotations

from datetime import date
from typing import Any

from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Choose, annotate and verify one week's reading (normally run by Celery beat on Mondays)."

    def add_arguments(self, parser: Any) -> None:
        parser.add_argument("--week", help="Any date in the week, YYYY-MM-DD (default: this week)")
        parser.add_argument("--mode", choices=["full_text", "guided"], default="full_text")
        parser.add_argument("--force", action="store_true", help="Replace an existing reading for that week")

    def handle(self, *args: Any, **opts: Any) -> None:
        from apps.agent.runtime_factory import get_llm
        from apps.jobs.adapters.base import PoliteClient
        from apps.language.pipeline import offline  # noqa: F401
        from apps.language.pipeline.run import run_weekly
        from apps.language.selectors import today

        try:
            week = date.fromisoformat(opts["week"]) if opts["week"] else today()
        except ValueError as exc:
            raise CommandError("--week must be YYYY-MM-DD") from exc
        llm = get_llm("strong", feature="weekly_read")
        with PoliteClient(min_interval=10.0) as client:
            obj = run_weekly(week, opts["mode"], llm=llm, client=client, force=opts["force"])
        if obj is None:
            self.stdout.write(self.style.WARNING("No source or no suitable article."))
            return
        checks = obj.checks or {}
        self.stdout.write(f"{obj.status}: {obj.title} ({obj.url})")
        self.stdout.write(f"model={obj.model} calls={checks.get('calls')} seconds={checks.get('seconds')} "
                          f"tokens in/out={obj.input_tokens}/{obj.output_tokens}")  # fmt: skip
        for problem in checks.get("problems", []):
            self.stdout.write(self.style.WARNING(f"  - {problem}"))
