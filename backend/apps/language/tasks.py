from __future__ import annotations

from celery import shared_task
from django.contrib.auth import get_user_model

from apps.notifications.models import Notification
from apps.notifications.services import notify

from . import services
from .selectors import today


@shared_task(name="language.weekly_read", soft_time_limit=540, time_limit=600)
def weekly_read() -> dict[str, str]:
    """Monday morning: choose and annotate this week's reading in each mode that has a source."""
    from apps.agent.runtime_factory import get_llm
    from apps.jobs.adapters.base import PoliteClient

    from .pipeline import offline  # noqa: F401  (registers offline fixtures)
    from .pipeline.run import run_weekly

    out = {}
    with PoliteClient(min_interval=10.0) as client:  # Global Voices asks for a 10-second crawl delay
        for mode in ("full_text", "guided"):
            obj = run_weekly(today(), mode, llm=get_llm("strong", feature="weekly_read"), client=client)
            out[mode] = obj.status if obj else "none"
            if obj and obj.status == "draft":
                for staff in get_user_model().objects.filter(is_active=True, is_staff=True):
                    if staff.is_superuser or staff.has_perm("language.change_weeklyread"):
                        notify(staff, Notification.Verb.WEEKLY_READ_DRAFT, target_type="weekly_read", target_id=obj.pk,
                               data={"name": obj.title, "admin_url": ""})  # fmt: skip
    return out


@shared_task(name="language.expire_speaking", time_limit=120)
def expire_speaking() -> int:
    return services.expire_stale()


@shared_task(name="language.purge_coach")
def purge_coach() -> int:
    from django.utils import timezone

    from apps.core.models import DailyCount

    from .models import CoachSession
    from .practice import cutoff

    DailyCount.objects.filter(key__startswith="coach.", day__lt=timezone.localdate()).delete()
    return CoachSession.objects.filter(created_at__lte=cutoff()).delete()[0]
