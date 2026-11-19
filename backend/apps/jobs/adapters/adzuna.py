"""Adzuna search API: https://developer.adzuna.com/docs/search

GET https://api.adzuna.com/v1/api/jobs/{country}/search/{page}?app_id=…&app_key=…

Needs ADZUNA_APP_ID and ADZUNA_APP_KEY. Adzuna's terms (developer.adzuna.com/docs/terms_of_service)
allow publishing listings with an "Adzuna" label linked to the local Adzuna site on each listing,
and ask organisations to agree a licence after a 14-day trial, so the seeded source is inactive
until COAN has confirmed terms with Adzuna. Without keys the source is skipped, not failed.
"""

from __future__ import annotations

from typing import Any

from django.conf import settings

from .base import PoliteClient, RawJob, SourceSkipped, SourceSpec, parse_iso

API = "https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"
ATTRIBUTION_URL = {"ca": "https://www.adzuna.ca", "us": "https://www.adzuna.com"}


def parse_adzuna(payload: dict[str, Any], country: str) -> list[RawJob]:
    jobs = []
    for job in payload.get("results", []):
        loc = job.get("location") or {}
        area = loc.get("area") or []
        # area is [country, region, district, town]; rebuild "Town, Region, Country"
        location = ", ".join(reversed([a for a in area if a])) or loc.get("display_name", "")
        jobs.append(
            RawJob(
                external_id=str(job["id"]),
                title=(job.get("title") or "").strip(),
                company=(job.get("company") or {}).get("display_name") or "",
                location_raw=location,
                url=job.get("redirect_url") or "",
                posted_at=parse_iso(job.get("created")),
                description_html=job.get("description") or "",
                employment_type=job.get("contract_time") or "",
                extra={"attribution": ATTRIBUTION_URL.get(country, ATTRIBUTION_URL["ca"])},
            )
        )
    return jobs


class AdzunaAdapter:
    kind = "adzuna"

    def fetch(self, client: PoliteClient, source: SourceSpec) -> list[RawJob]:
        app_id, app_key = getattr(settings, "ADZUNA_APP_ID", ""), getattr(settings, "ADZUNA_APP_KEY", "")
        if not (app_id and app_key):
            raise SourceSkipped("ADZUNA_APP_ID / ADZUNA_APP_KEY are not set")
        cfg = source.config
        country = cfg.get("country", "ca")
        out: list[RawJob] = []
        for page in range(1, int(cfg.get("max_pages", 3)) + 1):
            params = {
                "app_id": app_id,
                "app_key": app_key,
                "results_per_page": 50,
                "max_days_old": cfg.get("max_days_old", 14),
                "content-type": "application/json",
            }
            if cfg.get("what"):
                params["what"] = cfg["what"]
            if cfg.get("category"):
                params["category"] = cfg["category"]
            batch = parse_adzuna(client.get_json(API.format(country=country, page=page), params=params), country)
            out += batch
            if len(batch) < 50:
                break
        return out
