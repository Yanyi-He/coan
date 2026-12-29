"""Lever postings API: https://github.com/lever/postings-api

GET https://api.lever.co/v0/postings/{site}?mode=json
Public, no key. robots.txt asks for a 1-second crawl delay.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from .base import PoliteClient, RawJob, SourceSpec, job_rows

API = "https://api.lever.co/v0/postings/{site}?mode=json"


def parse_lever(payload: list[dict[str, Any]], company: str) -> list[RawJob]:
    jobs = []
    for job in job_rows(payload):
        cats = job.get("categories") or {}
        locations = cats.get("allLocations") or ([cats["location"]] if cats.get("location") else [])
        created = job.get("createdAt")
        country = job.get("country") or ""
        location = "; ".join(locations)
        if country and country.upper() in {"CA", "US"} and country.upper() not in location.upper():
            location = f"{location}, {country.upper()}" if location else country.upper()
        jobs.append(
            RawJob(
                external_id=str(job["id"]),
                title=(job.get("text") or "").strip(),
                company=company,
                location_raw=location,
                url=job.get("hostedUrl") or "",
                posted_at=datetime.fromtimestamp(created / 1000, tz=UTC) if isinstance(created, int | float) else None,
                description_html=job.get("description") or job.get("descriptionPlain") or "",
                employment_type=cats.get("commitment") or "",
                remote_hint=job.get("workplaceType") or "",
                extra={"team": cats.get("team")},
            )
        )
    return jobs


class LeverAdapter:
    kind = "lever"

    def fetch(self, client: PoliteClient, source: SourceSpec) -> list[RawJob]:
        url = API.format(site=source.config["site"])
        client.ensure_allowed(url)
        return parse_lever(client.get_json(url), source.company)
