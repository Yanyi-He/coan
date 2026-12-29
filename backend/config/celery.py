import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("coan")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.beat_schedule = {
    "events-send-reminders": {
        "task": "apps.events.tasks.send_upcoming_reminders",
        "schedule": crontab(minute="*/15"),
    },
    "events-close-finished": {
        "task": "apps.events.tasks.complete_finished_events",
        "schedule": crontab(minute=5),
    },
    "agent-refresh-policy-cache": {
        "task": "agent.flush_policy",
        "schedule": crontab(minute="*/5"),
    },
    "jobs-crawl-all": {
        "task": "jobs.crawl_all",
        # Check for missed runs after sleep or downtime. Only sources due in this window are queued.
        "schedule": crontab(minute="5,20,35,50"),
        "kwargs": {"scheduled": True},
        "options": {"expires": 900},
    },
    "language-weekly-read": {
        "task": "language.weekly_read",
        "schedule": crontab(day_of_week="mon", hour=6, minute=0),
    },
    "language-purge-coach": {
        "task": "language.purge_coach",
        "schedule": crontab(minute=15),
    },
    "language-expire-speaking": {
        "task": "language.expire_speaking",
        "schedule": crontab(hour=7, minute=10),
    },
    "newsletter-deliver": {
        "task": "newsletter.deliver_pending",
        "schedule": crontab(hour=9, minute=30),
    },
    "career-purge": {
        "task": "career.purge",
        "schedule": crontab(hour=3, minute=40),
    },
    "career-reconcile": {
        "task": "career.reconcile",
        "schedule": 120.0,
    },
    "core-translate-backlog": {
        "task": "core.translate_backlog",
        "schedule": crontab(minute=35, hour="*/2"),
    },
    "core-outbox-relay": {
        "task": "core.outbox_relay",
        "schedule": 30.0,
    },
    # One ping per queue per minute: each worker's healthcheck (deploy/compose.prod.yml) reads its age
    **{
        f"core-ping-{queue}": {"task": "core.ping", "schedule": 60.0, "options": {"queue": queue, "expires": 50}}
        for queue in ("celery", "crawl", "agents")
    },
    "agent-flag-stale-knowledge": {
        "task": "agent.flag_stale_knowledge",
        "schedule": crontab(hour=6, minute=0),
    },
}
