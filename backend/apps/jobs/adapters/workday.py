"""Workday career sites (the JSON search the site's own page uses).

POST https://{host}/wday/cxs/{tenant}/{site}/jobs  {"limit": 20, "offset": n, "searchText": ""}

Workday has no single documented public API, so every tenant is checked first:
robots.txt must allow both the career site path and /wday/cxs/. Requests carry the career
site as Origin and Referer, as the site's own page does, at most `max_pages` pages per run.
Listings carry no description; the category comes from the title.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from typing import Any

from .base import PoliteClient, RawJob, SourceSpec, job_rows

PAGE_SIZE = 20
_DAYS = re.compile(r"(\d+)\+?\s+days?\s+ago", re.I)


def parse_posted_on(text: str, now: datetime) -> datetime | None:
    low = (text or "").lower()
    if "today" in low:
        return now
    if "yesterday" in low:
        return now - timedelta(days=1)
    match = _DAYS.search(low)
    return now - timedelta(days=int(match.group(1))) if match else None


def parse_workday(payload: dict[str, Any], *, host: str, site: str, company: str, now: datetime) -> list[RawJob]:
    jobs = []
    for job in job_rows(payload, "jobPostings"):
        path = job.get("externalPath") or ""
        if not path:
            continue
        bullets = job.get("bulletFields") or []
        jobs.append(
            RawJob(
                external_id=str(bullets[0]) if bullets else path,
                title=(job.get("title") or "").strip(),
                company=company,
                location_raw=job.get("locationsText") or "",
                url=f"https://{host}/{site}{path}",
                posted_at=parse_posted_on(job.get("postedOn") or "", now),
                employment_type=job.get("timeType") or "",
                remote_hint=job.get("remoteType") or "",
            )
        )
    if payload["jobPostings"] and not jobs:
        raise ValueError("Workday returned postings without job paths")
    return jobs


class WorkdayAdapter:
    kind = "workday"

    def fetch(self, client: PoliteClient, source: SourceSpec) -> list[RawJob]:
        cfg = source.config
        host, tenant, site = cfg["host"], cfg["tenant"], cfg["site"]
        base = f"https://{host}"
        api = f"{base}/wday/cxs/{tenant}/{site}/jobs"
        client.ensure_allowed(f"{base}/{site}/", api)
        headers = {"Origin": base, "Referer": f"{base}/{site}", "Accept": "application/json"}
        now = datetime.now(tz=UTC)
        out: list[RawJob] = []
        for page in range(int(cfg.get("max_pages", 5))):
            payload = client.post_json(
                api,
                {
                    "appliedFacets": cfg.get("applied_facets", {}),
                    "limit": PAGE_SIZE,
                    "offset": page * PAGE_SIZE,
                    "searchText": cfg.get("search_text", ""),
                },
                headers=headers,
            )
            batch = parse_workday(payload, host=host, site=site, company=source.company, now=now)
            out += batch
            if len(payload["jobPostings"]) < PAGE_SIZE:
                break
        return out
