"""Private spoken practice and a mergeable, append-only vocabulary history."""

import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count, F
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from rest_framework import permissions, serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from agent_runtime.coach import ROUNDS, SCENARIOS, coach_turn
from agent_runtime.harness import Budget, BudgetExceeded, MemoryStore, RunContext
from apps.agent.runtime_factory import get_client, price_table, site_governor
from apps.core import quota
from apps.core.exceptions import DomainError
from apps.core.permissions import ensure_verified
from apps.core.text import redact_pii

from .models import CoachSession, WordProgress, WordReview

logger = logging.getLogger(__name__)
WORDS = json.loads((Path(__file__).parent / "data" / "words.json").read_text())


def cutoff() -> datetime:
    return timezone.now() - timedelta(days=30)


def sessions(user: Any) -> Any:
    return CoachSession.objects.filter(user=user, created_at__gt=cutoff())


def describe(s: CoachSession, *, detail: bool = True) -> dict[str, Any]:
    result = dict(id=str(s.pk), scenario=s.scenario, lang=s.lang, created_at=s.created_at, count=len(s.turns))
    if detail:
        result.update(opening=SCENARIOS[s.scenario][1], turns=s.turns)
    return result


class Start(serializers.Serializer):
    scenario = serializers.ChoiceField(choices=list(SCENARIOS))
    lang = serializers.ChoiceField(choices=["en", "zh"])
    consent = serializers.BooleanField()

    def validate_consent(self, value: bool) -> bool:
        if not value:
            raise serializers.ValidationError("Consent is required.")
        return value


class Turn(serializers.Serializer):
    text = serializers.CharField(max_length=600)
    number = serializers.IntegerField(min_value=1, max_value=ROUNDS)


def lock_member(user: Any) -> None:
    get_object_or_404(get_user_model().objects.select_for_update(), pk=user.pk, is_active=True)


@method_decorator(never_cache, name="dispatch")
class PrivateView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = "write"

    def initial(self, request: Request, *args: Any, **kwargs: Any) -> None:
        super().initial(request, *args, **kwargs)
        member = request.query_params.get("member")
        if member is not None and member != str(request.user.pk):
            raise DomainError(code="account_changed", status_code=409)


class CoachList(PrivateView):
    def get(self, request: Request) -> Response:
        return Response([describe(s, detail=False) for s in sessions(request.user).order_by("-created_at")])

    @transaction.atomic
    def post(self, request: Request) -> Response:
        ensure_verified(request.user)
        form = Start(data=request.data)
        form.is_valid(raise_exception=True)
        lock_member(request.user)
        if not quota.take(f"coach.{request.user.pk}", limit=settings.COACH_PER_DAY) or not quota.take(
            "language.coach", limit=settings.COACH_SITE_PER_DAY
        ):
            raise DomainError(code="coach_limit", status_code=429)
        session = CoachSession.objects.create(
            user=request.user, scenario=form.validated_data["scenario"], lang=form.validated_data["lang"]
        )
        return Response(describe(session), status=201)


def generate(s: CoachSession, text: str) -> dict[str, Any]:
    store = MemoryStore()
    ctx = RunContext(
        store=store,
        llm_for=get_client,
        lang=s.lang,
        budget=Budget(max_calls=3, max_tokens=20000, max_seconds=22),
        prices=price_table(),
        governor=site_governor(),
        feature="coach",
        inputs={
            "scenario": s.scenario,
            "text": text,
            "round": len(s.turns) + 1,
            "history": [{"learner": t["text"], "coach": t["reply"]} for t in s.turns],
        },
    )
    feedback = coach_turn(ctx)
    return {
        "text": text,
        **json.loads(redact_pii(feedback.model_dump_json())),
        "sample": not get_client("fast").available,
        "at": timezone.now().isoformat(),
        "usage": ctx.budget.snapshot(),
    }


class CoachDetail(PrivateView):
    throttle_scope = "agent"

    def get(self, request: Request, pk: UUID) -> Response:
        return Response(describe(get_object_or_404(sessions(request.user), pk=pk)))

    def delete(self, request: Request, pk: UUID) -> Response:
        get_object_or_404(sessions(request.user), pk=pk).delete()
        return Response(status=204)

    def post(self, request: Request, pk: UUID) -> Response:
        ensure_verified(request.user)
        form = Turn(data=request.data)
        form.is_valid(raise_exception=True)
        text = redact_pii(form.validated_data["text"])
        n = form.validated_data["number"]
        lease = uuid4()
        with transaction.atomic():
            s = get_object_or_404(sessions(request.user).select_for_update(), pk=pk)
            if n <= len(s.turns) and s.turns[n - 1]["text"] == text:
                return Response(describe(s))
            if n != len(s.turns) + 1 or (s.busy_until and s.busy_until > timezone.now()):
                raise DomainError(code="coach_conflict", status_code=409)
            s.lease = lease
            s.busy_until = timezone.now() + timedelta(seconds=90)
            s.save(update_fields=["lease", "busy_until"])
        # No database transaction across an HTTP request. Deletion or expiry wins against a late reply.
        claimed = sessions(request.user).filter(pk=pk, lease=lease)
        try:
            event = generate(s, text)
        except Exception as exc:
            claimed.update(lease=None, busy_until=None)
            logger.warning("coach turn failed (%s)", type(exc).__name__)
            code = "coach_limit" if isinstance(exc, BudgetExceeded) and exc.what == "spend" else "coach_unavailable"
            raise DomainError(code=code, status_code=503) from None
        s.turns = [*s.turns, event]
        if not claimed.filter(created_at__gt=cutoff()).update(turns=s.turns, lease=None, busy_until=None):
            raise DomainError(code="coach_conflict", status_code=409)
        return Response(describe(s))


class Review(serializers.Serializer):
    word = serializers.ChoiceField(choices=WORDS)
    event_id = serializers.UUIDField()
    at = serializers.DateTimeField()
    rating = serializers.IntegerField(min_value=1, max_value=4)
    mode = serializers.ChoiceField(choices=["meaning", "spelling"])

    def validate_at(self, value: datetime) -> datetime:
        if value.year < 2020 or value > timezone.now() + timedelta(minutes=10):
            raise serializers.ValidationError("Invalid review time.")
        return value


class Card(serializers.Serializer):
    word = serializers.ChoiceField(choices=WORDS)
    reps = serializers.IntegerField(min_value=1)
    due = serializers.DateTimeField()
    stability = serializers.FloatField(min_value=0, max_value=1e6)
    difficulty = serializers.FloatField(min_value=0, max_value=10)
    state = serializers.IntegerField(min_value=0, max_value=3)
    lapses = serializers.IntegerField(min_value=0)
    scheduled_days = serializers.IntegerField(min_value=0)
    elapsed_days = serializers.IntegerField(min_value=0)
    learning_steps = serializers.IntegerField(min_value=0)
    last_review = serializers.DateTimeField()


class Sync(serializers.Serializer):
    events = Review(many=True, max_length=250)
    cards = Card(many=True, max_length=250)


class WordSync(PrivateView):
    def get(self, request: Request) -> Response:
        return self.history(request)

    def history(self, request: Request, words: set[str] | None = None) -> Response:
        rows = WordReview.objects.filter(progress__user=request.user, progress__deck=WordProgress.CURRENT_DECK)
        if words is not None:
            rows = rows.filter(progress__word__in=words)
        return Response(
            list(rows.order_by("at", "event_id").values("event_id", "at", "mode", "rating", word=F("progress__word")))
        )

    @transaction.atomic
    def post(self, request: Request) -> Response:
        form = Sync(data=request.data)
        form.is_valid(raise_exception=True)
        lock_member(request.user)
        events = form.validated_data["events"]
        cards = {c["word"]: c for c in form.data["cards"]}
        changed = {e["word"] for e in events}
        WordProgress.objects.bulk_create(
            [WordProgress(user=request.user, word=w) for w in sorted(changed)], ignore_conflicts=True
        )
        queryset = WordProgress.objects.filter(user=request.user, deck=WordProgress.CURRENT_DECK, word__in=changed)
        ids = dict(queryset.values_list("word", "id"))
        WordReview.objects.bulk_create(
            [
                WordReview(
                    progress_id=ids[e["word"]], event_id=e["event_id"], at=e["at"], mode=e["mode"], rating=e["rating"]
                )
                for e in events
            ],
            ignore_conflicts=True,
        )
        # The event log wins over stale client snapshots after two devices work offline.
        updates = []
        for progress in queryset.annotate(total=Count("reviews")):
            card = cards.get(progress.word, {})
            progress.card = card if card.get("reps") == progress.total else {}
            updates.append(progress)
        WordProgress.objects.bulk_update(updates, ["card"])
        return self.history(request, changed if request.query_params.get("changed") == "1" else None)
