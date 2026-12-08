"""Newsletter: double opt-in subscription, confirmation, unsubscribe and batched sending.

Tokens are signed email addresses (django.core.signing), so links need no table lookups and
cannot be guessed. The confirmation link expires after CONFIRM_MAX_AGE; the unsubscribe link
never expires, because it is in every issue.
"""

from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.core import signing
from django.db import transaction
from django.utils import timezone

from apps.core import emails
from apps.core.tasks import queue_email

from .models import Delivery, Issue, Subscriber

CONFIRM_SALT = "newsletter.confirm"
UNSUBSCRIBE_SALT = "newsletter.unsubscribe"
CONFIRM_MAX_AGE = timedelta(days=7)
# Don't send a second confirmation email to the same address within this window.
CONFIRM_RESEND_AFTER = timedelta(minutes=10)


def normalise(email: str) -> str:
    return email.strip().lower()


def confirm_token(email: str) -> str:
    return signing.TimestampSigner(salt=CONFIRM_SALT).sign(normalise(email))


def unsubscribe_token(email: str) -> str:
    return signing.Signer(salt=UNSUBSCRIBE_SALT).sign(normalise(email))


def _url(lang: str, path: str, token: str) -> str:
    return f"{settings.SITE_URL.rstrip('/')}/{'en' if lang == 'en' else 'zh'}{path}?token={token}"


@transaction.atomic
def subscribe(*, email: str, lang: str, consent_text: str, source: str = "footer") -> None:
    """Record the request and send a confirmation link. The caller always answers the same way,
    so the endpoint never reveals whether an address is already subscribed."""
    email = normalise(email)
    lang = "en" if lang == "en" else "zh"
    now = timezone.now()
    sub = Subscriber.objects.select_for_update().filter(email=email).first()
    if sub and sub.status == Subscriber.Status.CONFIRMED:
        return
    if sub is None:
        sub = Subscriber(email=email)
    elif sub.confirm_sent_at and now - sub.confirm_sent_at < CONFIRM_RESEND_AFTER:
        return
    sub.lang = lang
    sub.status = Subscriber.Status.PENDING
    sub.consent_text = consent_text[:1000]
    sub.consent_source = source[:40]
    sub.consented_at = now
    sub.confirm_sent_at = now
    sub.save()
    queue_email("newsletter_confirm", email, lang, {"confirm_url": _url(lang, "/newsletter/confirm", confirm_token(email))})


class InvalidToken(Exception):
    pass


def confirm(token: str) -> Subscriber:
    try:
        email = signing.TimestampSigner(salt=CONFIRM_SALT).unsign(token, max_age=CONFIRM_MAX_AGE)
    except signing.BadSignature as exc:  # includes SignatureExpired
        raise InvalidToken from exc
    sub = Subscriber.objects.filter(email=email).first()
    if sub is None or sub.status == Subscriber.Status.UNSUBSCRIBED:
        raise InvalidToken
    if sub.status != Subscriber.Status.CONFIRMED:
        sub.status = Subscriber.Status.CONFIRMED
        sub.confirmed_at = timezone.now()
        sub.save(update_fields=["status", "confirmed_at", "updated_at"])
    return sub


def unsubscribe(token: str) -> Subscriber:
    try:
        email = signing.Signer(salt=UNSUBSCRIBE_SALT).unsign(token)
    except signing.BadSignature as exc:
        raise InvalidToken from exc
    sub = Subscriber.objects.filter(email=email).first()
    if sub is None:
        raise InvalidToken
    if sub.status != Subscriber.Status.UNSUBSCRIBED:
        sub.status = Subscriber.Status.UNSUBSCRIBED
        sub.unsubscribed_at = timezone.now()
        sub.save(update_fields=["status", "unsubscribed_at", "updated_at"])
    return sub


# -- sending -----------------------------------------------------------------------------------
@transaction.atomic
def queue_issue(issue: Issue) -> int:
    """Create one delivery per confirmed subscriber. Sending happens in daily batches."""
    issue = Issue.objects.select_for_update().get(pk=issue.pk)
    if issue.status != Issue.Status.DRAFT:
        return 0
    subscribers = Subscriber.objects.filter(status=Subscriber.Status.CONFIRMED)
    rows = [Delivery(issue=issue, subscriber=s) for s in subscribers]
    Delivery.objects.bulk_create(rows, ignore_conflicts=True)
    issue.status = Issue.Status.SENDING
    issue.queued_at = timezone.now()
    issue.save(update_fields=["status", "queued_at", "updated_at"])
    return len(rows)


def sent_today() -> int:
    start = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    return Delivery.objects.filter(status=Delivery.Status.SENT, sent_at__gte=start).count()


def issue_message(issue: Issue, sub: Subscriber) -> emails.EmailMessage:
    lang = sub.lang
    unsubscribe_url = _url(lang, "/newsletter/unsubscribe", unsubscribe_token(sub.email))
    return emails.EmailMessage(
        template="newsletter_issue",
        to=[sub.email],
        lang=lang,
        context={
            "subject": issue.subject_en if lang == "en" else issue.subject_zh,
            "body": issue.body_en if lang == "en" else issue.body_zh,
            "unsubscribe_url": unsubscribe_url,
            "org_name": settings.ORG_NAME,
            "org_address": settings.ORG_MAILING_ADDRESS,
        },
        headers={"List-Unsubscribe": f"<{unsubscribe_url}>"},
    )


def deliver_pending(limit: int | None = None) -> int:
    """Send queued deliveries, at most NEWSLETTER_DAILY_LIMIT per day (the email provider's free tier
    is a daily cap; transactional mail needs the rest). Issues finish over several days if needed."""
    budget = (limit if limit is not None else settings.NEWSLETTER_DAILY_LIMIT) - sent_today()
    # People who left after an issue was queued are skipped up front; they cost no quota.
    Delivery.objects.filter(status=Delivery.Status.QUEUED).exclude(
        subscriber__status=Subscriber.Status.CONFIRMED
    ).update(status=Delivery.Status.SKIPPED, updated_at=timezone.now())
    sent = 0
    queue = Delivery.objects.filter(status=Delivery.Status.QUEUED).select_related("issue", "subscriber").order_by("id")
    for delivery in queue.iterator():
        if sent >= budget:
            break
        sub = delivery.subscriber
        try:
            emails.send(issue_message(delivery.issue, sub))
        except OSError as exc:
            delivery.status, delivery.error = Delivery.Status.FAILED, str(exc)[:200]
        else:
            delivery.status, delivery.sent_at = Delivery.Status.SENT, timezone.now()
            sent += 1
        delivery.save(update_fields=["status", "sent_at", "error", "updated_at"])
    for issue in Issue.objects.filter(status=Issue.Status.SENDING):
        if not issue.deliveries.filter(status=Delivery.Status.QUEUED).exists():
            issue.status, issue.sent_at = Issue.Status.SENT, timezone.now()
            issue.save(update_fields=["status", "sent_at", "updated_at"])
    return sent
