"""Greenhouse job board API: https://developers.greenhouse.io/job-board.html

GET https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs?content=true
Public, no key. `content` is entity-escaped HTML.
"""

from __future__ import annotations

from typing import Any

from .base import PoliteClient, RawJob, SourceSpec, job_rows, parse_iso

API = "https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true"


def parse_greenhouse(payload: dict[str, Any], company: str) -> list[RawJob]:
    jobs = []
    for job in job_rows(payload, "jobs"):
        offices = [o.get("name", "") for o in job.get("offices") or [] if o.get("name")]
        location = (job.get("location") or {}).get("name") or "; ".join(offices)
        jobs.append(
            RawJob(
                external_id=str(job["id"]),
                title=(job.get("title") or "").strip(),
                company=company or job.get("company_name") or "",
                location_raw=location,
                url=job.get("absolute_url") or "",
                posted_at=parse_iso(job.get("first_published")) or parse_iso(job.get("updated_at")),
                description_html=job.get("content") or "",
                extra={"departments": [d.get("name") for d in job.get("departments") or []]},
            )
        )
    return jobs


class GreenhouseAdapter:
    kind = "greenhouse"

    def fetch(self, client: PoliteClient, source: SourceSpec) -> list[RawJob]:
        url = API.format(token=source.config["board_token"])
        client.ensure_allowed(url)
        return parse_greenhouse(client.get_json(url), source.company)
