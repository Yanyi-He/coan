from __future__ import annotations

import io

import pytest

RESUME = """Alex Sample
alex.sample@example.com | (416) 555-0100 | linkedin.com/in/alex-sample
12 Example Street, Toronto, ON M5V 2T6
EXPERIENCE
Software Developer, Example Corp — Toronto, ON    Jan 2023 – Present
• Built REST APIs in Python and Django serving 2 million requests per day
• Responsible for deploying services to AWS with Docker
• Helped with code reviews for the team
Data Analyst, Sample Ltd    Mar 2020 – Dec 2022
• Wrote SQL reports in PostgreSQL that the finance team used for month-end close
• Reported weekly to three department heads on budget variance
EDUCATION
BSc Computer Science, Sample University    2016 – 2020
SKILLS
Python, Django, SQL, Docker, AWS, Git
"""

JD = """Backend Developer
About the role
You will build services for our payments team.
Requirements
- 3+ years of experience with Python and Django
- Experience with AWS and Docker
- Strong SQL skills (PostgreSQL)
- Experience with Kubernetes in production
Nice to have
- Familiarity with Kafka
"""


@pytest.fixture
def resume_text() -> str:
    return RESUME


@pytest.fixture
def jd_text() -> str:
    return JD


def make_pdf(runs: list[tuple[str, float, str, float]]) -> bytes:
    """A one-page PDF. Each run is (text, font size, fill colour operator, y)."""
    body = []
    for text, size, color, y in runs:
        safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        body.append(f"{color} BT /F1 {size} Tf 50 {y} Td ({safe}) Tj ET")
    stream = "\n".join(body).encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []
    for i, obj in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % i + obj + b"\nendobj\n")
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    for off in offsets:
        out.write(b"%010d 00000 n \n" % off)
    out.write(b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objects) + 1, xref))
    return out.getvalue()
