"""The beat scheduler marks itself alive on every tick."""

import os
import time
from unittest import mock

from celery.beat import PersistentScheduler

from apps.core import beat


def test_every_tick_touches_the_heartbeat_file(tmp_path, monkeypatch):
    heartbeat = tmp_path / "beat-alive"
    monkeypatch.setattr(beat, "HEARTBEAT_FILE", heartbeat)
    scheduler = beat.HeartbeatScheduler.__new__(beat.HeartbeatScheduler)  # no app or schedule file needed

    with mock.patch.object(PersistentScheduler, "tick", return_value=5.0) as parent_tick:
        assert scheduler.tick() == 5.0
        first = heartbeat.stat().st_mtime
        os.utime(heartbeat, (first - 600, first - 600))  # pretend the last tick was ten minutes ago
        scheduler.tick()

    assert parent_tick.call_count == 2
    assert heartbeat.stat().st_mtime > time.time() - 60


def test_an_unwritable_heartbeat_does_not_stop_scheduling(monkeypatch, tmp_path):
    monkeypatch.setattr(beat, "HEARTBEAT_FILE", tmp_path / "missing-dir" / "beat-alive")
    scheduler = beat.HeartbeatScheduler.__new__(beat.HeartbeatScheduler)
    with mock.patch.object(PersistentScheduler, "tick", return_value=1.0):
        assert scheduler.tick() == 1.0
