from __future__ import annotations

import json
import logging
from collections.abc import Iterator
from dataclasses import asdict
from datetime import timedelta
from typing import Any

from django.conf import settings
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from agent_runtime.gateway import BudgetExceeded
from agent_runtime.text import jaccard
from agent_runtime.types import ChatMessage, TurnResult, UserContext
from apps.core import outbox, quota
from apps.core.exceptions import DomainError
from apps.core.text import redact_pii

from . import signals
from .models import AgentFeedback, AgentSession, AgentTurn
from .runtime_factory import build_agent, site_governor

logger = logging.getLogger(__name__)
REPHRASE_SIMILARITY = 0.5
REPHRASE_WINDOW = timedelta(minutes=5)
REWARD_DELAY_SECONDS = 30 * 60
MAX_QUERY_CHARS = 2000


def sse(event: str, data: dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


def _history(session: AgentSession, limit: int = 3) -> list[ChatMessage]:
    turns = list(session.turns.order_by("-index")[:limit])[::-1]
    messages: list[ChatMessage] = []
    for t in turns:
        messages += [ChatMessage("user", t.query), ChatMessage("assistant", t.answer)]
    return messages


def _mark_previous(session: AgentSession, query: str) -> AgentTurn | None:
    prev = session.turns.order_by("-index").first()
    if prev is None:
        return None
    recent = timezone.now() - prev.created_at < REPHRASE_WINDOW
    if recent and jaccard(prev.query, query) >= REPHRASE_SIMILARITY and prev.rating is None:
        prev.rephrased = True
    else:
        prev.continued = True
    prev.save(update_fields=["rephrased", "continued"])
    return prev


def stream_turn(user: Any, session: AgentSession, raw_query: str) -> Iterator[str]:
    """Run one agent turn, streaming SSE frames, and persist it for learning."""
    query = redact_pii(raw_query.strip())[:MAX_QUERY_CHARS]
    if not query:
        raise DomainError("Ask a question first.", code="empty_query")

    with transaction.atomic():  # the signal and the reward update it triggers commit together
        prev = _mark_previous(session, query)
        if prev is not None:
            outbox.publish("agent.apply_turn_reward", prev.pk)

    ctx = UserContext(
        lang=session.lang,
        province=user.province,
        city=user.city,
        arrived_year=user.arrived_year,
        turn_index=session.turns.count(),
    )
    history = _history(session)
    result: TurnResult | None = None
    # When today's model budget is spent the assistant still answers, from the knowledge base alone.
    offline = site_governor().headroom() <= 0
    if offline:
        yield sse("notice", {"code": "daily_limit"})
    elif not quota.take(f"agent.member:{user.pk}", limit=settings.ASSISTANT_USER_DAILY_LIMIT):
        # Each member's own allowance, so one account cannot spend the whole site's budget
        offline = True
        yield sse("notice", {"code": "user_daily_limit"})
    try:
        for event in build_agent(offline=offline).run(query, history, ctx):
            if event.type == "done":
                result = event.data["result"]
                break
            yield sse(event.type, event.data)
    except BudgetExceeded:
        yield sse(
            "error", {"code": "daily_limit", "message": "Today's online answers are used up. Try again tomorrow."}
        )
        return
    except Exception:
        logger.exception("agent.turn_failed")
        yield sse("error", {"code": "agent_error", "message": "The assistant is unavailable. Please try again."})
        return

    assert result is not None
    with transaction.atomic():
        index = (session.turns.aggregate(m=Max("index"))["m"] or 0) + 1
        turn = AgentTurn.objects.create(
            session=session,
            index=index,
            query=query,
            answer=result.answer,
            features=result.features,
            arm=result.arm,
            propensity=result.propensity,
            action_probs=result.action_probs,
            policy_name=result.policy_name,
            policy_version=result.policy_version,
            citations=[asdict(c) for c in result.citations],
            steps=result.steps,
            critic=result.critic,
            revised=result.revised,
            latency_ms=result.latency_ms,
            input_tokens=result.input_tokens,
            output_tokens=result.output_tokens,
        )
        if not session.title:
            session.title = query[:60]
        session.save(update_fields=["title", "updated_at"])
        outbox.publish("agent.apply_turn_reward", turn.pk, countdown=REWARD_DELAY_SECONDS)

    logger.info("agent.turn", extra={"arm": result.arm, "duration_ms": result.latency_ms})
    yield sse(
        "done",
        {
            "turn_id": turn.pk,
            "arm": result.arm,
            "propensity": round(result.propensity, 4),
            "critic": result.critic,
            "revised": result.revised,
            "latency_ms": result.latency_ms,
            "policy_version": result.policy_version,
        },
    )


@transaction.atomic
def give_feedback(user: Any, turn: AgentTurn, *, rating: int, reasons: list[str], comment: str) -> AgentFeedback:
    if turn.session.user_id != user.pk:
        raise DomainError("You can only rate your own conversations.", code="forbidden", status_code=403)
    feedback, created = AgentFeedback.objects.update_or_create(
        turn=turn, user=user, defaults={"rating": rating, "reasons": reasons, "comment": comment[:500]}
    )
    AgentTurn.objects.filter(pk=turn.pk).update(rating=rating)
    if created:
        signals.feedback_given.send(sender=AgentFeedback, feedback=feedback)
    outbox.publish("agent.apply_turn_reward", turn.pk)
    return feedback


def record_signal(user: Any, turn: AgentTurn, kind: str) -> None:
    if turn.session.user_id != user.pk:
        raise DomainError("Not your conversation.", code="forbidden", status_code=403)
    if kind == "citation_click" and not turn.citation_clicked:
        with transaction.atomic():
            AgentTurn.objects.filter(pk=turn.pk).update(citation_clicked=True)
            outbox.publish("agent.apply_turn_reward", turn.pk)
