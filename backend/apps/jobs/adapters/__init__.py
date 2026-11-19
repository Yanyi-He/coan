"""Registry of job-board adapters, keyed by JobSource.kind."""

from __future__ import annotations

from .adzuna import AdzunaAdapter
from .ashby import AshbyAdapter
from .base import Adapter, PoliteClient, RawJob, SourceBlocked, SourceSkipped, SourceSpec
from .greenhouse import GreenhouseAdapter
from .lever import LeverAdapter
from .workday import WorkdayAdapter

ADAPTERS: dict[str, Adapter] = {
    a.kind: a for a in (GreenhouseAdapter(), LeverAdapter(), AshbyAdapter(), WorkdayAdapter(), AdzunaAdapter())
}

__all__ = ["ADAPTERS", "Adapter", "PoliteClient", "RawJob", "SourceBlocked", "SourceSkipped", "SourceSpec"]
