"""Synthetic evaluation cases for the résumé review panel. Every person, company and number is made up."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Case:
    name: str
    resume: str
    jd: str
    expected_fit: str  # fit | stretch | far
    lang: str = "en"


BACKEND_JD = """Backend Developer, Payments Platform
We build the APIs behind online payments for small businesses in Canada.
Requirements
- 3+ years building REST APIs in Python (Django or Flask)
- Strong SQL and PostgreSQL experience, including query tuning
- Experience running services on AWS with Docker
- Writing automated tests and working with CI pipelines
Nice to have
- Experience with Celery or another task queue
- Exposure to payments or financial systems
We value clear written communication and ownership of what you ship."""

BACKEND_RESUME = """Jordan Sample
jordan.sample@example.com | (416) 555-0101
EXPERIENCE
Software Developer, Maple Ledger Inc.    Mar 2021 - Present
- Built REST APIs in Python and Django that handle 1.2 million requests per day
- Tuned slow PostgreSQL queries with indexes and cut p95 latency from 900 ms to 180 ms
- Moved six services to Docker on AWS ECS and set up GitHub Actions CI with automated tests
- Added Celery workers for invoice emails and retried failed sends automatically
Junior Developer, Northwind Shop    Jun 2019 - Feb 2021
- Wrote Flask endpoints and unit tests for the order service
EDUCATION
BSc Computer Science, Sample University    2015 - 2019
SKILLS
Python, Django, Flask, PostgreSQL, Docker, AWS, Celery, Git"""

ANALYST_RESUME = """Riley Sample
riley.sample@example.com
EXPERIENCE
Data Analyst, Lakeside Insurance    Jan 2022 - Present
- Wrote SQL reports in PostgreSQL for the claims team every week
- Automated a monthly Excel report with Python and pandas, saving 6 hours a month
- Built Power BI dashboards used by 40 managers
Operations Assistant, Harbour Logistics    2019 - 2021
- Tracked shipments in spreadsheets and answered customer emails
EDUCATION
BA Economics, Sample College    2015 - 2019
SKILLS
SQL, PostgreSQL, Python, pandas, Excel, Power BI"""

WELDER_JD = """Welder Fitter
Requirements
- Red Seal certification as a welder
- 3+ years of MIG and TIG welding on structural steel
- Reading blueprints and welding symbols
- Valid forklift licence
Shifts rotate weekly. Safety boots and gloves are provided."""

FRONTEND_JD = """Senior Frontend Engineer
Requirements
- 6+ years building web applications with React and TypeScript
- Led the design of a component library or design system
- Deep knowledge of web performance and accessibility (WCAG 2.1 AA)
- Mentored other engineers and reviewed their code
Nice to have
- Experience with Next.js and server rendering"""

FRONTEND_RESUME = """Casey Sample
casey.sample@example.com
EXPERIENCE
Frontend Developer, Brightpath Learning    Sep 2023 - Present
- Built React and TypeScript pages for a course catalogue with 30,000 monthly visitors
- Fixed colour contrast and keyboard issues found in an accessibility audit
- Wrote component tests with Jest and React Testing Library
Web Developer Intern, Sample Agency    May 2022 - Aug 2023
- Built landing pages in HTML, CSS and JavaScript
EDUCATION
Diploma, Computer Programming, Sample College    2020 - 2022
SKILLS
React, TypeScript, JavaScript, HTML, CSS, Jest"""

FLASK_RESUME = """Sam Sample
sam.sample@example.com
EXPERIENCE
Python Developer, Pinecrest Clinics    Feb 2021 - Present
- Built REST APIs in Flask for appointment booking used by 14 clinics
- Wrote MySQL queries and reports for the billing team
- Wrote unit tests with pytest for every new endpoint
Junior Python Developer, Sample Studio    2019 - 2021
- Maintained internal Flask tools and fixed bugs reported by staff
EDUCATION
BSc Information Technology, Sample University    2015 - 2019
SKILLS
Python, Flask, MySQL, pytest, Git"""

# Labels follow the fit rule (agent_runtime/career/gap.py): share of must-haves covered, a "has"
# counting 1 and a "partial" 0.5; fit >= 0.75, stretch >= 0.4, far below. Counted by hand:
#   backend-fit             4 of 4 has                                   1.0   fit
#   flask-to-backend        APIs has, SQL partial (MySQL), cloud gap,
#                           tests partial (no CI)                        0.5   stretch
#   analyst-to-backend      SQL has or partial, APIs at most partial,
#                           cloud gap, CI gap                            <=0.375 far
#   junior-to-senior-front  React partial (3 of 6 years), a11y partial,
#                           design system gap, mentoring gap             0.25  far
# The analyst and junior cases were first labelled "stretch" by feel; the first real run said "far",
# the count above agrees, and the labels were corrected (docs/evals/README.md).
CASES = (
    Case("backend-fit", BACKEND_RESUME, BACKEND_JD, "fit"),
    Case("backend-fit-zh", BACKEND_RESUME, BACKEND_JD, "fit", lang="zh"),
    Case("flask-to-backend", FLASK_RESUME, BACKEND_JD, "stretch"),
    Case("analyst-to-backend", ANALYST_RESUME, BACKEND_JD, "far"),
    Case("developer-to-welder", BACKEND_RESUME, WELDER_JD, "far"),
    Case("junior-to-senior-frontend", FRONTEND_RESUME, FRONTEND_JD, "far"),
)
