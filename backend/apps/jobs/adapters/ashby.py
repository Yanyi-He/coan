"""Ashby public job posting API: https://developers.ashbyhq.com/docs/public-job-posting-api

GET https://api.ashbyhq.com/posting-api/job-board/{job_board_name}
Public, no key. Unlisted postings (isListed = false) are skipped.
"""

from __future__ import annotations

from typing import Any

from .base import PoliteClient, RawJob, SourceSpec, job_rows, parse_iso

API = "https://api.ashbyhq.com/posting-api/job-board/{name}"


def _address_text(address: dict[str, Any] | None) -> str:
    postal = (address or {}).get("postalAddress") or {}
    parts = [postal.get("addressLocality"), postal.get("addressRegion"), postal.get("addressCountry")]
    return ", ".join(p for p in parts if p)


def parse_ashby(payload: dict[str, Any], company: str) -> list[RawJob]:
    jobs = []
    for job in job_rows(payload, "jobs"):
        if job.get("isListed") is False:
            continue
        places = [job.get("location") or "", _address_text(job.get("address"))]
        for extra in job.get("secondaryLocations") or []:
            places += [extra.get("location") or "", _address_text(extra.get("address"))]
        # Prefer the structured address (it carries the country), then the free-text names
        ordered = [places[1], places[0], *places[2:]]
        location = "; ".join(dict.fromkeys(p for p in ordered if p))
        jobs.append(
            RawJob(
                external_id=str(job["id"]),
                title=(job.get("title") or "").strip(),
                company=company,
                location_raw=location,
                url=job.get("jobUrl") or "",
                posted_at=parse_iso(job.get("publishedAt")),
                description_html=job.get("descriptionHtml") or job.get("descriptionPlain") or "",
                employment_type=job.get("employmentType") or "",
                remote_hint="remote" if job.get("isRemote") else (job.get("workplaceType") or ""),
                extra={"department": job.get("department"), "team": job.get("team")},
            )
        )
    return jobs


class AshbyAdapter:
    kind = "ashby"

    def fetch(self, client: PoliteClient, source: SourceSpec) -> list[RawJob]:
        url = API.format(name=source.config["board"])
        client.ensure_allowed(url)
        return parse_ashby(client.get_json(url), source.company)
