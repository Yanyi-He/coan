from __future__ import annotations

from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from agent_runtime.reward import RewardSignals, compute_reward

from . import runtime_factory
from .models import AgentTurn, KnowledgeDocument


@shared_task(name="agent.apply_turn_reward")
def apply_turn_reward(turn_id: int) -> float | None:
    """Compute the turn's reward from all signals so far and update (or revise) the bandit posterior.

    Idempotent: re-running with unchanged signals is a no-op; changed signals
    replace the earlier reward exactly (see Policy.revise).
    """
    with transaction.atomic():
        turn = AgentTurn.objects.select_for_update().filter(pk=turn_id).first()
        if turn is None:
            return None
        reward = compute_reward(
            RewardSignals(
                rating=turn.rating,
                critic_score=turn.critic.get("score") if turn.critic else None,
                rephrased=turn.rephrased,
                citation_clicked=turn.citation_clicked,
                continued=turn.continued,
                latency_ms=turn.latency_ms,
            )
        )
        previous = turn.reward
        if previous is not None and abs(previous - reward) < 1e-9:
            return reward
        runtime_factory.apply_reward(turn.features, turn.arm, reward, previous)
        turn.reward = reward
        turn.reward_applied_at = timezone.now()
        turn.save(update_fields=["reward", "reward_applied_at"])
    return reward


@shared_task(name="agent.flush_policy")
def flush_policy() -> None:
    """Safety net: make web processes re-read the policy even if a cache write was lost."""
    from django.core.cache import cache

    from .models import BanditState

    row = BanditState.objects.filter(policy_name=settings.AGENT["POLICY"]).first()
    if row:
        cache.set(runtime_factory.policy_version_key(row.policy_name), row.version, None)


@shared_task(name="agent.flag_stale_knowledge")
def flag_stale_knowledge() -> int:
    cutoff = timezone.localdate() - timedelta(days=settings.AGENT["KNOWLEDGE_STALE_DAYS"])
    return KnowledgeDocument.objects.filter(reviewed_at__lt=cutoff, needs_review=False).update(needs_review=True)
