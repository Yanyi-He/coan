"""One part of a résumé review as a trace: the run, its stages, and the model calls under each stage.

Names follow the OpenTelemetry conventions for generative AI
(https://github.com/open-telemetry/semantic-conventions-genai). The trace id is the review's id.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from django.conf import settings

from agent_runtime.career.pipeline import STAGES, TAILOR_STAGES
from apps.core.tracing import CLIENT, Span, span_id

from .models import ResumeReview


def provider(model: str) -> str:
    """Prefer the billed model, even if provider settings changed before export."""
    if model.startswith("deepseek-"):
        return "deepseek"
    if model.startswith("gpt-"):
        return "openai"
    if model.startswith("claude-"):
        return "anthropic"
    if model == "offline":
        return "offline"
    name = settings.AGENT["PROVIDER"]
    if name == "auto":
        return "anthropic" if settings.AGENT["ANTHROPIC_API_KEY"] else "openai"
    return name


def spans(review: ResumeReview, *, first_seq: int = 0, last_seq: int = 0) -> list[Span]:
    """One worker attempt. A queued export is bound to a closed range of events at publication."""
    events = review.events.all()
    if last_seq:
        events = events.filter(seq__range=(first_seq, last_seq))
    rows = list(events)
    if not rows or (last_seq and rows[-1].seq != last_seq):
        return []
    last = rows[-1]
    meta = last.payload if last_seq else {}
    phase = meta.get("phase", review.phase)
    attempt = meta.get("attempt", review.attempt)
    error = meta.get("error", review.error_code)
    status = last.type.removeprefix("run.") if last_seq else review.status
    tailoring = phase == ResumeReview.Phase.TAILOR
    stages = [s.name for s in (TAILOR_STAGES if tailoring else STAGES)]
    trace, root = review.pk.hex, span_id(review.pk, phase, attempt)
    begun: dict[str, datetime] = {}
    ended: dict[str, datetime] = {}
    for event in rows:
        name = event.payload.get("name")
        if event.type == "stage.started" and name in stages:
            begun[name] = event.created_at  # a resumed run starts its stage again: the last start counts
        elif event.type == "stage.completed" and name in begun:
            ended[name] = event.created_at
    if not begun:
        return []
    finish = last.created_at
    unfinished = [n for n in stages if n in begun and n not in ended]
    out = [
        Span(
            trace,
            root,
            f"resume_{phase}",
            min(begun.values()),
            finish,
            attributes={
                "coan.lang": review.lang,
                "coan.attempt": attempt,
                "coan.recoveries": meta.get("recoveries", review.recoveries),
                "coan.preset": (review.inputs.get("choice") or {}).get("preset", "") if tailoring else "",
                "coan.status": status,
            },
            error=error,
        )
    ]
    for name, start in begun.items():
        failed = error if name in unfinished else ""
        out.append(Span(trace, span_id(root, name), name, start, ended.get(name, finish), parent=root, error=failed))
    usage = (review.usage or {}).get("rows", [])
    for n, row in enumerate(r for r in usage if r.get("run_attempt", attempt) == attempt):
        if row.get("stage") not in begun or "at" not in row:
            continue
        start = datetime.fromtimestamp(row["at"] / 1000, UTC)
        out.append(
            Span(
                trace,
                span_id(root, n, row["at"], row["agent"]),
                f"chat {row['model']}",
                start,
                start + timedelta(milliseconds=row["latency_ms"]),
                parent=span_id(root, row["stage"]),
                kind=CLIENT,
                attributes={
                    "gen_ai.operation.name": "chat",
                    "gen_ai.provider.name": provider(row["model"]),
                    "gen_ai.request.model": row["model"],
                    "gen_ai.agent.name": row["agent"],
                    "gen_ai.output.type": "json",
                    "gen_ai.usage.input_tokens": row["input_tokens"],
                    "gen_ai.usage.output_tokens": row["output_tokens"],
                    "gen_ai.usage.cache_read.input_tokens": row["cached_input_tokens"],
                    "coan.prompt": row["prompt"],
                    "coan.attempts": row["attempts"],
                    "coan.cost_usd": float(row["cost"]),
                },
                error="" if row["ok"] else "invalid_output",
            )
        )
    return out
