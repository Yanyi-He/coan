"""Redemption and donation workflows.

A redemption is one transaction: lock the member's points account (serialises
their concurrent orders), check limits, claim stock with a conditional UPDATE,
debit points with a conditional UPDATE, then write the order. Any failure rolls
everything back, so stock and balance can never go negative.
"""

from __future__ import annotations

import secrets
from collections.abc import Iterable
from typing import Any

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import F, Sum
from django.utils import timezone
from django.utils.text import slugify

from apps.core.exceptions import Conflict, DomainError
from apps.core.fields import tr
from apps.core.permissions import ensure_verified
from apps.core.tasks import queue_email
from apps.core.text import detect_lang
from apps.core.translate import request_bilingual
from apps.notifications.models import Notification
from apps.notifications.services import notify
from apps.points import services as points
from apps.points.models import PointAccount, PointTransaction
from apps.points.rules import LEVELS

from . import signals
from .models import Donation, Product, Redemption

LEVEL_ORDER = {code: i for i, (_t, code, _en, _zh) in enumerate(LEVELS)}
FULFILLMENT_NOTES = {
    "pickup": {
        "en": "We'll email you when it's ready to pick up at the COAN office (Mon–Fri, 10:00–18:00).",
        "zh": "备好后我们会邮件通知你到 COAN 办公室领取（周一至周五 10:00–18:00）。",
    },
    "shipping": {
        "en": "We ship within 5 business days using the address you provided.",
        "zh": "我们会在 5 个工作日内按你填写的地址寄出。",
    },
    "digital": {
        "en": "Your code will appear in your orders within one business day.",
        "zh": "兑换码会在 1 个工作日内显示在“我的订单”中。",
    },
    "booking": {
        "en": "A volunteer will contact you within two business days to book a time.",
        "zh": "志愿者会在 2 个工作日内联系你预约时间。",
    },
}


def redeem(
    user: Any,
    product: Product,
    *,
    quantity: int = 1,
    idempotency_key: str,
    shipping: dict[str, str] | None = None,
    note: str = "",
) -> Redemption:
    ensure_verified(user)
    if quantity < 1:
        raise DomainError("Quantity must be at least 1.", code="invalid_quantity")
    existing = Redemption.objects.filter(user=user, idempotency_key=idempotency_key).first()
    if existing:
        return existing  # retried request

    try:
        with transaction.atomic():
            account = PointAccount.objects.select_for_update().get(user=user)
            product = Product.objects.get(pk=product.pk)
            if not product.is_active:
                raise DomainError("This item is no longer available.", code="unavailable")
            if product.min_level and LEVEL_ORDER.get(account.level, 0) < LEVEL_ORDER.get(product.min_level, 0):
                raise DomainError(
                    "Reach a higher member level to redeem this item.",
                    code="level_required",
                    extra={"min_level": product.min_level},
                )
            if product.fulfillment == Product.Fulfillment.SHIPPING and not (shipping or {}).get("address"):
                raise DomainError("Add a shipping address.", code="address_required")
            if product.per_user_limit is not None:
                owned = (
                    Redemption.objects.filter(user=user, product=product)
                    .exclude(status=Redemption.Status.CANCELLED)
                    .aggregate(n=Sum("quantity"))["n"]
                    or 0
                )
                if owned + quantity > product.per_user_limit:
                    raise DomainError(
                        "You've reached the limit for this item.",
                        code="limit_reached",
                        extra={"limit": product.per_user_limit},
                    )

            claimed = Product.objects.filter(pk=product.pk, stock__gte=quantity).update(
                stock=F("stock") - quantity, redeemed_count=F("redeemed_count") + quantity
            )
            if not claimed:
                raise Conflict("Not enough stock left.", code="out_of_stock")

            cost = product.points_price * quantity
            order = Redemption.objects.create(
                user=user,
                product=product,
                quantity=quantity,
                points_spent=cost,
                shipping=shipping or {},
                note=note,
                idempotency_key=idempotency_key,
            )
            points.spend(
                user,
                cost,
                rule_code="redemption",
                ref_type="redemption",
                ref_id=order.pk,
                idempotency_key=f"redemption:{order.pk}",
            )
    except IntegrityError as exc:
        raise Conflict("This order was already placed.", code="duplicate_order") from exc

    lang = user.preferred_language
    queue_email(
        "redemption_placed",
        user.email,
        lang,
        {
            "name": user.name,
            "product": tr(product.name, lang),
            "quantity": str(quantity),
            "points": str(order.points_spent),
            "order_id": f"R{order.pk:06d}",
            "fulfillment_note": FULFILLMENT_NOTES[product.fulfillment][lang],
            "cta_url": f"{settings.SITE_URL}/{lang}/account/orders",
            "cta_label": "查看订单" if lang == "zh" else "View order",
        },
    )
    return order


OPEN_STATUSES = {Redemption.Status.PLACED, Redemption.Status.READY}


@transaction.atomic
def cancel_redemption(actor: Any, order: Redemption) -> Redemption:
    """Members cancel their own orders until they are prepared; staff can also cancel prepared ones."""
    order = Redemption.objects.select_for_update().select_related("product", "user").get(pk=order.pk)
    if order.user_id != actor.pk and not actor.is_staff:
        raise DomainError("Not your order.", code="forbidden", status_code=403)
    cancellable = OPEN_STATUSES if actor.is_staff else {Redemption.Status.PLACED}
    if order.status not in cancellable:
        raise Conflict("This order can no longer be cancelled.", code="not_cancellable")
    _cancel_and_refund(order, note=f"Order R{order.pk:06d} cancelled")
    _notify_cancelled(order, actor)
    return order


def _cancel_and_refund(order: Redemption, *, note: str) -> None:
    """Cancel a locked open order, put the stock back and return the points."""
    order.status = Redemption.Status.CANCELLED
    order.save(update_fields=["status", "updated_at"])
    Product.objects.filter(pk=order.product_id).update(
        stock=F("stock") + order.quantity, redeemed_count=F("redeemed_count") - order.quantity
    )
    spend_txn = PointTransaction.objects.get(user=order.user, idempotency_key=f"redemption:{order.pk}")
    points.refund(order.user, spend_txn, note=note)


def _notify_cancelled(order: Redemption, actor: Any) -> None:
    # notify() skips members cancelling their own orders
    notify(
        order.user,
        Notification.Verb.ORDER_UPDATED,
        actor=actor,
        target_type="redemption",
        target_id=order.pk,
        data={"status": Redemption.Status.CANCELLED},
    )


def retire_products(slugs: Iterable[str]) -> tuple[int, int]:
    """Take products off the shop and cancel their open orders, refunding the points.

    Safe to run more than once. Each order is cancelled in its own transaction, so one failure
    leaves the rest done and a rerun picks up where it stopped. Returns (products retired, orders
    cancelled).
    """
    slugs = list(slugs)
    retired = Product.objects.filter(slug__in=slugs, is_active=True).update(is_active=False)
    cancelled = 0
    open_orders = Redemption.objects.filter(product__slug__in=slugs, status__in=OPEN_STATUSES)
    for pk in open_orders.values_list("pk", flat=True):
        with transaction.atomic():
            order = Redemption.objects.select_for_update().select_related("product", "user").get(pk=pk)
            if order.status not in OPEN_STATUSES:
                continue
            _cancel_and_refund(order, note=f"Order R{order.pk:06d} cancelled: item withdrawn")
            _notify_cancelled(order, None)
            cancelled += 1
    return retired, cancelled


@transaction.atomic
def advance_redemption(staff: Any, order: Redemption, status: str) -> Redemption:
    if not staff.is_staff:
        raise DomainError("Staff only.", code="forbidden", status_code=403)
    allowed = {
        Redemption.Status.PLACED: {Redemption.Status.READY, Redemption.Status.FULFILLED},
        Redemption.Status.READY: {Redemption.Status.FULFILLED},
    }
    order = Redemption.objects.select_for_update().get(pk=order.pk)
    if status not in allowed.get(order.status, set()):
        raise Conflict(f"Can't move an order from {order.status} to {status}.", code="invalid_transition")
    order.status = status
    if status == Redemption.Status.FULFILLED:
        order.fulfilled_at = timezone.now()
    order.save(update_fields=["status", "fulfilled_at", "updated_at"])
    notify(
        order.user,
        Notification.Verb.ORDER_UPDATED,
        actor=staff,
        target_type="redemption",
        target_id=order.pk,
        data={"status": status},
    )
    return order


@transaction.atomic
def submit_donation(user: Any, data: dict[str, Any], photos: list[Any] | None = None) -> Donation:
    ensure_verified(user)
    donation = Donation.objects.create(donor=user, **data)
    for image in (photos or [])[:6]:
        donation.photos.create(image=image)
    return donation


@transaction.atomic
def review_donation(
    staff: Any,
    donation: Donation,
    *,
    accept: bool,
    value_band: str | None = None,
    note: str = "",
    list_points_price: int | None = None,
) -> Donation:
    if not staff.is_staff:
        raise DomainError("Staff only.", code="forbidden", status_code=403)
    donation = Donation.objects.select_for_update().select_related("donor").get(pk=donation.pk)
    if donation.status != Donation.Status.SUBMITTED:
        raise Conflict("This donation was already reviewed.", code="already_reviewed")
    donation.reviewer, donation.reviewed_at, donation.review_note = staff, timezone.now(), note
    if not accept:
        donation.status = Donation.Status.REJECTED
        donation.save(update_fields=["status", "reviewer", "reviewed_at", "review_note"])
        return donation

    donation.status = Donation.Status.ACCEPTED
    if value_band:
        donation.value_band = value_band
    if list_points_price:
        donation.listed_product = Product.objects.create(
            slug=f"{slugify(donation.title)[:50] or 'item'}-{secrets.token_hex(3)}",
            # Only the language the donor wrote in; the other interface lists it once it is translated
            name={detect_lang(donation.title): donation.title},
            description={detect_lang(donation.description): donation.description},
            category=Product.Category.COMMUNITY_ITEM,
            fulfillment=Product.Fulfillment.PICKUP,
            points_price=list_points_price,
            stock=1,
            per_user_limit=1,
            donated_by=donation.donor,
        )
        request_bilingual(donation.listed_product)
    donation.save(update_fields=["status", "value_band", "reviewer", "reviewed_at", "review_note", "listed_product"])
    signals.donation_accepted.send(sender=Donation, donation=donation)
    donation.refresh_from_db(fields=["points_awarded"])

    lang = donation.donor.preferred_language
    notify(
        donation.donor,
        Notification.Verb.DONATION_ACCEPTED,
        actor=staff,
        target_type="donation",
        target_id=donation.pk,
        data={"points": donation.points_awarded},
    )
    queue_email(
        "donation_accepted",
        donation.donor.email,
        lang,
        {
            "name": donation.donor.name,
            "item": donation.title,
            "points": str(donation.points_awarded),
        },
    )
    return donation
