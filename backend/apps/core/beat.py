"""Celery beat scheduler with a liveness file for the container healthcheck.

The schedule file lives on tmpfs and shelve writes it through mmap, so its modification time does not
change while beat runs; a healthcheck on that file reports a healthy beat as dead. This scheduler
touches HEARTBEAT_FILE on every tick instead. Beat ticks at least every 30 s (the outbox relay runs
that often), so the healthcheck in deploy/compose.prod.yml allows three minutes.
"""

from __future__ import annotations

import os
from pathlib import Path

from celery.beat import PersistentScheduler

HEARTBEAT_FILE = Path(os.environ.get("BEAT_HEARTBEAT_FILE", "/tmp/beat-alive"))


class HeartbeatScheduler(PersistentScheduler):
    def tick(self, *args, **kwargs):
        try:
            HEARTBEAT_FILE.touch()
        except OSError:
            pass  # a read-only or missing /tmp must not stop scheduling; the healthcheck will notice
        return super().tick(*args, **kwargs)
