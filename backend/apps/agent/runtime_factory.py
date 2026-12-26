"""Builds the agent runtime with Django-backed knowledge, tools and policy state.

Per-process caches are invalidated through version numbers kept in Redis, so a
policy update in a Celery worker reaches every web process within one request.
"""

from __future__ import annotations

import threading
from typing import Any

from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from agent_runtime.agent import SettlementAgent
from agent_runtime.gateway import Budget, Meter, MeteredLLM, PriceTable
from agent_runtime.llm import LLM, build_llm
from agent_runtime.policy import build_policy
from agent_runtime.retrieval import HybridRetriever
from agent_runtime.tools import QUERY_PARAM, TOOL_DESCRIPTIONS, TOPIC_PARAM, ToolRegistry
from agent_runtime.types import Document

from .models import BanditState, KnowledgeDocument
from .promotion import configured_promotion
from .spend import DatabaseGovernor

KB_VERSION_KEY = "agent:kb:version"
_lock = threading.Lock()
_local: dict[str, Any] = {}


def policy_version_key(name: str) -> str:
    return f"agent:policy:{name}:version"


# ---------------------------------------------------------------------------
# LLM
# ---------------------------------------------------------------------------
PROFILES = ("fast", "strong", "judge")
FEATURES = (
    "assistant",
    "career",
    "coach",
    "concierge",
    "translate",
    "weekly_read",
    "jobs_classify",
    "eval",
    "other",
)


def get_client(profile: str | None = None) -> LLM:
    """The process-wide provider client, unmetered. Only agent runs use it directly: RunContext wraps it
    in a meter of its own (run budget plus the site governor). Everything else calls get_llm.

    No argument: the default model (LLM_MODEL). `profile` picks a named model from
    settings.AGENT["PROFILES"]; each profile gets its own cached client.
    """
    if profile is not None and profile not in PROFILES:
        raise ValueError(f"Unknown LLM profile {profile!r}; expected one of {', '.join(PROFILES)}")
    key = f"llm:{profile or 'default'}"
    with _lock:
        if key not in _local:
            cfg = settings.AGENT
            model, extra_body = cfg["MODEL"], cfg.get("EXTRA_BODY") or {}
            if profile is not None:
                spec = cfg.get("PROFILES", {}).get(profile, {})
                model = spec.get("model") or model
                if spec.get("extra_body") is not None:
                    extra_body = spec["extra_body"]
            client = build_llm(
                cfg["PROVIDER"],
                model=model,
                anthropic_key=cfg["ANTHROPIC_API_KEY"],
                openai_base_url=cfg["OPENAI_BASE_URL"],
                openai_key=cfg["OPENAI_API_KEY"],
                extra_body=extra_body,
            )
            promo = configured_promotion(client, cfg)
            if promo:
                client.promotion = promo  # type: ignore[attr-defined]
            _local[key] = client
        return _local[key]


def price_table() -> PriceTable:
    with _lock:
        if "prices" not in _local:
            _local["prices"] = PriceTable.from_config(settings.AGENT["PRICES"])
        return _local["prices"]


def site_governor() -> DatabaseGovernor:
    return DatabaseGovernor(settings.AGENT["DAILY_SPEND_LIMIT"])


def get_llm(
    profile: str | None = None,
    *,
    feature: str = "other",
    max_calls: int | None = None,
    max_seconds: float | None = None,
) -> MeteredLLM:
    """A client for `feature` whose every request counts against the site's daily spend cap.

    `max_calls` and `max_seconds` also cap this client: requests (retries and repairs included) and the
    time from now, for callers that answer someone waiting on a page.

    Raises agent_runtime.gateway.BudgetExceeded("spend") when the cap has no room; callers fall back to
    their offline behaviour (the assistant answers from the knowledge base alone)."""
    if feature not in FEATURES:
        raise ValueError(f"Unknown feature {feature!r}; expected one of {', '.join(FEATURES)}")
    budget = None
    if max_calls is not None or max_seconds is not None:
        budget = Budget(max_calls=max_calls or 40, max_seconds=max_seconds or 480.0)
    meter = Meter(prices=price_table(), budget=budget, governor=site_governor(), feature=feature)
    return MeteredLLM(get_client(profile), meter)


def reset_llm_cache() -> None:
    """Drop cached clients (tests, or after changing settings at runtime)."""
    with _lock:
        for key in [k for k in _local if isinstance(k, str) and (k.startswith("llm:") or k == "prices")]:
            del _local[key]


# ---------------------------------------------------------------------------
# Knowledge base
# ---------------------------------------------------------------------------
def bump_kb_version() -> None:
    cache.set(KB_VERSION_KEY, timezone.now().timestamp(), None)


def _documents() -> list[Document]:
    docs = []
    for row in KnowledgeDocument.objects.filter(is_active=True):
        for lang in ("en", "zh"):
            body = (row.body or {}).get(lang)
            if body:
                docs.append(
                    Document(
                        slug=f"{row.slug}:{lang}",
                        title=row.title.get(lang) or row.slug,
                        body=body,
                        topic=row.topic,
                        lang=lang,
                        source_url=row.source_url,
                    )
                )
    return docs


def get_retriever() -> HybridRetriever:
    version = cache.get(KB_VERSION_KEY, 0)
    with _lock:
        if _local.get("kb_version") != version or "retriever" not in _local:
            _local["retriever"] = HybridRetriever(_documents())
            _local["kb_version"] = version
        return _local["retriever"]


# ---------------------------------------------------------------------------
# Policy
# ---------------------------------------------------------------------------
def get_policy() -> Any:
    name = settings.AGENT["POLICY"]
    version = cache.get(policy_version_key(name))
    with _lock:
        cached = _local.get(("policy", name))
        if cached is not None and version is not None and cached.version == version:
            return cached
        row = BanditState.objects.filter(policy_name=name).first()
        policy = build_policy(name, row.state if row else None)
        _local[("policy", name)] = policy
        cache.set(policy_version_key(name), policy.version, None)
        return policy


def apply_reward(features: list[float], arm: str, reward: float, previous: float | None) -> int:
    """Persist a posterior update under a row lock (called from Celery)."""
    import numpy as np

    name = settings.AGENT["POLICY"]
    with transaction.atomic():
        row, _ = BanditState.objects.select_for_update().get_or_create(policy_name=name)
        policy = build_policy(name, row.state or None)
        x = np.asarray(features, dtype=float)
        if previous is None:
            policy.update(x, arm, reward)
        else:
            policy.revise(x, arm, previous, reward)
        row.state, row.version = policy.to_state(), policy.version
        row.save(update_fields=["state", "version", "updated_at"])
    cache.set(policy_version_key(name), policy.version, None)
    return policy.version


# ---------------------------------------------------------------------------
# Tools backed by the database
# ---------------------------------------------------------------------------
TOOL_LABELS = {
    "en": {"event": "COAN event", "online": "Online", "forum": "Forum", "replies": "replies", "mentor": "Mentor"},
    "zh": {"event": "COAN 活动", "online": "线上", "forum": "论坛", "replies": "条回复", "mentor": "导师"},
}


def _search_events(query: str, lang: str = "en") -> list[dict[str, Any]]:
    from django.db.models import Q

    from apps.core.fields import has_text_in, tr_strict
    from apps.events.models import Event

    label = TOOL_LABELS.get(lang, TOOL_LABELS["en"])
    q = query.strip()[:60]
    qs = Event.objects.filter(has_text_in("title", lang), status=Event.Status.PUBLISHED, starts_at__gte=timezone.now())
    matched = qs.filter(
        Q(title__en__icontains=q)
        | Q(title__zh__icontains=q)
        | Q(summary__en__icontains=q)
        | Q(summary__zh__icontains=q)
        | Q(category__icontains=q)
    )
    out = []
    for e in (matched or qs).order_by("starts_at")[:3]:
        when = timezone.localtime(e.starts_at).strftime("%Y-%m-%d %H:%M")
        place = label["online"] if e.is_online else e.city or e.venue_name
        out.append(
            {
                "title": f"{label['event']}: {tr_strict(e.title, lang)}",
                "text": f"{when}, {place}. {tr_strict(e.summary, lang)}",
                "url": f"/events/{e.slug}",
            }
        )
    return out


def _search_forum(query: str, lang: str = "en") -> list[dict[str, Any]]:
    from apps.core.text import excerpt
    from apps.forum.selectors import post_feed

    label = TOOL_LABELS.get(lang, TOOL_LABELS["en"])
    return [
        {
            "title": f"{label['forum']}: {p.text_in('title', lang)}",
            "text": f"{excerpt(p.text_in('body', lang), 240)} ({p.comment_count} {label['replies']})",
            "url": f"/forum/p/{p.pk}",
        }
        for p in post_feed(q=query, sort="top", window="all", lang=lang)[:3]
    ]


def _find_mentors(topic: str, lang: str = "en") -> list[dict[str, Any]]:
    from apps.mentorship.selectors import mentor_directory

    label = TOOL_LABELS.get(lang, TOOL_LABELS["en"])
    open_ = mentor_directory(topic=topic, ui_lang=lang).filter(is_open=True)[:3]
    qs = open_ or mentor_directory(ui_lang=lang).filter(is_open=True)[:3]
    return [
        {
            "title": f"{label['mentor']}: {m.text_in('headline', lang)}",
            "text": f"{m.text_in('occupation', lang)}, {m.text_in('city', lang)}. {m.text_in('bio', lang)[:200]}",
            "url": "/mentorship/mentors",
        }
        for m in qs
    ]


def get_tools() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register("search_events", TOOL_DESCRIPTIONS["search_events"], QUERY_PARAM, _search_events)
    registry.register("search_forum", TOOL_DESCRIPTIONS["search_forum"], QUERY_PARAM, _search_forum)
    registry.register("find_mentors", TOOL_DESCRIPTIONS["find_mentors"], TOPIC_PARAM, _find_mentors)
    return registry


def build_agent(*, offline: bool = False) -> SettlementAgent:
    """The settlement assistant. `offline` answers from the knowledge base alone, without a model
    (used when the site's daily model budget is spent)."""
    from agent_runtime.llm import OfflineLLM

    cfg = settings.AGENT
    return SettlementAgent(
        llm=OfflineLLM() if offline else get_llm(feature="assistant"),
        retriever=get_retriever(),
        policy=get_policy(),
        tools=get_tools(),
        critic_threshold=cfg["CRITIC_THRESHOLD"],
        max_tokens=cfg["MAX_TOKENS"],
    )
