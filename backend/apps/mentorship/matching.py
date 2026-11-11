"""Explainable mentor recommendation score (pure Python)."""

from __future__ import annotations

from dataclasses import dataclass, field

WEIGHTS = {"needs": 0.35, "city": 0.20, "language": 0.15, "industry": 0.15, "availability": 0.15}


@dataclass(frozen=True)
class Seeker:
    needs: frozenset[str]
    city: str = ""
    province: str = ""
    languages: frozenset[str] = field(default_factory=frozenset)
    industry: str = ""


@dataclass(frozen=True)
class MentorCandidate:
    offers: frozenset[str]
    city: str = ""
    province: str = ""
    languages: frozenset[str] = field(default_factory=frozenset)
    industry: str = ""
    capacity: int = 1
    active_matches: int = 0


def jaccard(a: frozenset[str], b: frozenset[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def coverage(needs: frozenset[str], offers: frozenset[str]) -> float:
    """Share of the mentee's needs the mentor can help with (recall matters more than Jaccard here)."""
    if not needs:
        return 0.0
    return len(needs & offers) / len(needs)


def score(seeker: Seeker, mentor: MentorCandidate) -> tuple[float, dict[str, float]]:
    if mentor.active_matches >= mentor.capacity:
        return 0.0, {k: 0.0 for k in WEIGHTS}
    needs = 0.7 * coverage(seeker.needs, mentor.offers) + 0.3 * jaccard(seeker.needs, mentor.offers)
    if seeker.city and mentor.city and seeker.city.strip().lower() == mentor.city.strip().lower():
        city = 1.0
    elif seeker.province and seeker.province == mentor.province:
        city = 0.5
    else:
        city = 0.0
    language = 1.0 if seeker.languages & mentor.languages else 0.0
    same_field = 1.0 if seeker.industry and seeker.industry == mentor.industry else 0.0
    availability = 1 - mentor.active_matches / max(mentor.capacity, 1)
    parts = {"needs": needs, "city": city, "language": language, "industry": same_field, "availability": availability}
    total = sum(WEIGHTS[k] * v for k, v in parts.items())
    return round(total, 4), {k: round(v, 3) for k, v in parts.items()}
