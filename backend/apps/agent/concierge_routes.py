"""Places the Chat now concierge may send people, by key, with what the model is told about each.

The frontend owns the address, label and icon of every key (frontend/src/content/concierge.ts); a test
checks that both lists have the same keys. Descriptions state only what the page offers.
"""

from __future__ import annotations

from typing import Literal

RouteKey = Literal[
    "resume",
    "jobs",
    "english",
    "mentor",
    "volunteerDays",
    "networking",
    "settlement",
    "contact",
    "interview",
    "coding",
    "weekly",
    "events",
    "forum",
    "joinTeam",
    "donate",
    "shop",
]

ROUTES: dict[RouteKey, str] = {
    "resume": (
        "Résumé review: upload a résumé and a job posting, and AI reviewers score it and suggest edits. "
        "Free account needed."
    ),
    "jobs": "Open jobs in Canada collected from employers' career pages, with filters by place, field and date.",
    "english": "English practice: everyday expressions, a weekly article, and speaking practice.",
    "mentor": "Mentorship: a public directory of mentors who settled earlier, matched one to one with newcomers.",
    "volunteerDays": "Volunteer days such as tree planting and litter pickup, with dates and registration.",
    "networking": "Networking events and meetups for meeting people in the same field.",
    "settlement": (
        "Settlement advisor: an AI assistant that answers questions about settling in Canada (SIN, health cards, "
        "housing, taxes, banking, driving, schools) from reviewed guides, with sources."
    ),
    "contact": "Contact form that reaches COAN's volunteers.",
    "interview": "Mock interview with a volunteer, booked with community points.",
    "coding": "Four weeks with a coding practice partner, booked with community points.",
    "weekly": "This week's English article with translation notes, vocabulary and a short quiz.",
    "events": "All upcoming events and workshops.",
    "forum": "Community forum, where members ask and answer questions.",
    "joinTeam": "Apply to join COAN's volunteer team and help run the organisation.",
    "donate": "Donate money or items to COAN.",
    "shop": "Redeem community points for services offered by volunteers.",
}
