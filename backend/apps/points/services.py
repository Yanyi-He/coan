"""Points ledger: exactly-once awards, guarded spending, compensating reversals.

See docs/adr/0002-points-ledger.md.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import timedelta
from typing import Any

from django.core.cache import cache
from django.db import IntegrityError, transaction
from django.db.models import F
from django.utils import timezone

from apps.core.exceptions import Conflict, DomainError

from .models import CheckIn, PointAccount, PointRule, PointTransaction
from .rules import RULES_BY_CODE, RuleSpec

logger = logging.getLogger(__name__)
RULE_CACHE_KEY = "points:rules:v1"


class InsufficientPoints(DomainError):
    status_code = 402
    default_code = "insufficient_points"
    default_detail = "You don't have enough points."


@dataclass(frozen=True)
class EffectiveRule:
    code: str
    amount: int
    daily_cap: int | None
    lifetime_cap: int | None
    active: bool


def _effective_rules() -> dict[str, EffectiveRule]:
    rules = cache.get(RULE_CACHE_KEY)
    if rules is not None:
        return rules
    rules = {
        spec.code: EffectiveRule(spec.code, spec.amount, spec.daily_cap, spec.lifetime_cap, True)
        for spec in RULES_BY_CODE.values()
    }
    for row in PointRule.objects.all():
        rules[row.code] = EffectiveRule(row.code, row.amount, row.daily_cap, row.lifetime_cap, row.is_active)
    cache.set(RULE_CACHE_KEY, rules, 300)
    return rules


def invalidate_rule_cache() -> None:
    cache.delete(RULE_CACHE_KEY)


def get_rule(code: str) -> EffectiveRule:
    try:
        return _effective_rules()[code]
    except KeyError as exc:
        raise ValueError(f"Unknown point rule: {code}") from exc


def ensure_account(user: Any) -> PointAccount:
    account, _ = PointAccount.objects.get_or_create(user=user)
    return account


def _key(rule: str, ref_type: str, ref_id: Any) -> str:
    return f"{rule}:{ref_type}:{ref_id}"


def _local_day_start() -> Any:
    now = timezone.localtime()
    return now.replace(hour=0, minute=0, second=0, microsecond=0)


def award(
    user: Any,
    rule_code: str,
    *,
    ref_type: str = "",
    ref_id: Any = "",
    idempotency_key: str | None = None,
    note: str = "",
) -> PointTransaction | None:
    """Grant points for ``rule_code`` exactly once per idempotency key.

    Returns the transaction, or ``None`` when the rule is inactive, capped, or
    the award already happened. Safe to call from signal receivers and retries.
    """
    rule = get_rule(rule_code)
    if not rule.active or rule.amount == 0:
        return None
    key = idempotency_key or _key(rule_code, ref_type, ref_id or user.pk)

    with transaction.atomic():
        account = PointAccount.objects.select_for_update().filter(user=user).first()
        if account is None:
            PointAccount.objects.get_or_create(user=user)
            account = PointAccount.objects.select_for_update().get(user=user)

        if PointTransaction.objects.filter(user=user, idempotency_key=key).exists():
            return None
        txns = PointTransaction.objects.filter(user=user, rule_code=rule_code)
        if rule.lifetime_cap is not None and txns.count() >= rule.lifetime_cap:
            return None
        if rule.daily_cap is not None and txns.filter(created_at__gte=_local_day_start()).count() >= rule.daily_cap:
            return None

        delta = rule.amount
        if delta < 0:
            delta = -min(-delta, account.balance)  # penalties never push the balance below zero
            if delta == 0:
                return None
        return _apply(account, rule_code, delta, key, ref_type, str(ref_id), note)


def _apply(
    account: PointAccount, rule_code: str, delta: int, key: str, ref_type: str, ref_id: str, note: str
) -> PointTransaction | None:
    """Must run inside a transaction holding the account row lock.

    Balance update and ledger insert share one savepoint, so a duplicate key
    leaves both untouched and the caller's transaction intact.
    """
    if rule_code == "reversal":
        earned = delta  # an award that is taken back was never really earned
    elif rule_code in REFUND_CODES:
        earned = 0
    else:
        earned = max(delta, 0)
    try:
        with transaction.atomic():
            PointAccount.objects.filter(pk=account.pk).update(
                balance=F("balance") + delta, lifetime_earned=F("lifetime_earned") + earned
            )
            account.refresh_from_db(fields=["balance", "lifetime_earned"])
            txn = PointTransaction.objects.create(
                user_id=account.pk,
                rule_code=rule_code,
                delta=delta,
                balance_after=account.balance,
                ref_type=ref_type,
                ref_id=ref_id,
                idempotency_key=key,
                note=note,
            )
    except IntegrityError:
        account.refresh_from_db(fields=["balance", "lifetime_earned"])
        return None
    logger.info("points.applied", extra={"event": rule_code, "user_id": account.pk})
    return txn


def spend(
    user: Any,
    amount: int,
    *,
    rule_code: str = "redemption",
    ref_type: str = "",
    ref_id: Any = "",
    idempotency_key: str,
    note: str = "",
) -> PointTransaction:
    """Debit points atomically. Raises InsufficientPoints when the balance is too low."""
    if amount <= 0:
        raise ValueError("amount must be positive")
    try:
        with transaction.atomic():
            existing = PointTransaction.objects.filter(user=user, idempotency_key=idempotency_key).first()
            if existing:
                return existing
            # Conditional UPDATE is atomic: two concurrent spends can never both pass.
            updated = PointAccount.objects.filter(user=user, balance__gte=amount).update(balance=F("balance") - amount)
            if not updated:
                raise InsufficientPoints(extra={"required": amount})
            account = PointAccount.objects.get(user=user)
            return PointTransaction.objects.create(
                user=user,
                rule_code=rule_code,
                delta=-amount,
                balance_after=account.balance,
                ref_type=ref_type,
                ref_id=str(ref_id),
                idempotency_key=idempotency_key,
                note=note,
            )
    except IntegrityError as exc:
        raise Conflict("This request was already processed.", code="duplicate_request") from exc


# Ledger codes that give back spent points; they never count towards lifetime_earned (levels)
REFUND_CODES = frozenset({"redemption_refund", "speaking_refund"})


def refund(
    user: Any, original: PointTransaction, *, note: str = "", rule_code: str = "redemption_refund"
) -> PointTransaction | None:
    """Return points from a spend transaction (e.g. a cancelled redemption or speaking session)."""
    if rule_code not in REFUND_CODES:
        raise ValueError(f"{rule_code!r} is not a refund code")
    if original.delta >= 0:
        return None
    with transaction.atomic():
        account = PointAccount.objects.select_for_update().get(user=user)
        key = f"refund:{original.idempotency_key}"
        if PointTransaction.objects.filter(user=user, idempotency_key=key).exists():
            return None
        return _apply(account, rule_code, -original.delta, key, original.ref_type, original.ref_id, note)


def reverse(user: Any, rule_code: str, *, ref_type: str, ref_id: Any, note: str = "") -> PointTransaction | None:
    """Compensate a previous award (content removed, event deleted...)."""
    original_key = _key(rule_code, ref_type, ref_id)
    with transaction.atomic():
        original = PointTransaction.objects.filter(user=user, idempotency_key=original_key).first()
        if original is None or original.delta <= 0:
            return None
        account = PointAccount.objects.select_for_update().get(user=user)
        key = f"reversal:{original_key}"
        if PointTransaction.objects.filter(user=user, idempotency_key=key).exists():
            return None
        delta = -min(original.delta, account.balance)
        if delta == 0:
            return None
        return _apply(account, "reversal", delta, key, ref_type, str(ref_id), note or rule_code)


def daily_checkin(user: Any) -> dict[str, Any]:
    today = timezone.localdate()
    with transaction.atomic():
        account = PointAccount.objects.select_for_update().get(user=user)
        try:
            with transaction.atomic():
                CheckIn.objects.create(user=user, date=today)
        except IntegrityError as exc:
            raise Conflict("You've already checked in today.", code="already_checked_in") from exc

        had_yesterday = CheckIn.objects.filter(user=user, date=today - timedelta(days=1)).exists()
        account.checkin_streak = account.checkin_streak + 1 if had_yesterday else 1
        account.save(update_fields=["checkin_streak"])
        awarded = [award(user, "daily_checkin", ref_type="checkin", ref_id=today.isoformat())]
        if account.checkin_streak % 7 == 0:
            awarded.append(award(user, "checkin_streak_7", ref_type="streak", ref_id=today.isoformat()))
    account.refresh_from_db()
    return {
        "streak": account.checkin_streak,
        "awarded": sum(t.delta for t in awarded if t),
        "balance": account.balance,
    }


def reconcile(user: Any) -> tuple[int, int]:
    """Return (cached balance, ledger sum) for drift detection."""
    from django.db.models import Sum

    account = ensure_account(user)
    ledger = PointTransaction.objects.filter(user=user).aggregate(total=Sum("delta"))["total"] or 0
    return account.balance, ledger


def rule_spec(code: str) -> RuleSpec | None:
    return RULES_BY_CODE.get(code)
