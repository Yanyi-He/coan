from __future__ import annotations

import numpy as np
import pytest

from agent_runtime.types import Document

DOCS = [
    Document(
        "sin",
        "Social Insurance Number (SIN)",
        (
            "You need a Social Insurance Number to work in Canada and to receive government benefits.\n\n"
            "Apply online, by mail or in person at a Service Canada Centre. Bring your PR card or "
            "Confirmation of Permanent Residence, or a valid work or study permit.\n\n"
            "A SIN that starts with 9 is issued to temporary residents and expires with the permit."
        ),
        "daily_life",
        "en",
        "https://www.canada.ca/en/employment-social-development/services/sin.html",
    ),
    Document(
        "sin-zh",
        "社会保险号（SIN）",
        (
            "在加拿大工作和领取政府福利都需要社会保险号。\n\n"
            "可以在线申请、邮寄申请，或到 Service Canada 服务中心现场办理。需携带枫叶卡或永久居民确认函，或有效的工签、学签。\n\n"
            "以 9 开头的社会保险号发给临时居民，随签证到期。"
        ),
        "daily_life",
        "zh",
        "https://www.canada.ca/en/employment-social-development/services/sin.html",
    ),
    Document(
        "ohip",
        "Ontario health insurance (OHIP)",
        (
            "Ontario removed the three-month waiting period for OHIP, so eligible residents are covered once "
            "their application is approved.\n\n"
            "Apply in person at a ServiceOntario centre with proof of citizenship or immigration status, proof "
            "of Ontario residency and identity documents."
        ),
        "health",
        "en",
        "https://www.ontario.ca/page/apply-ohip-and-get-health-card",
    ),
    Document(
        "credit",
        "Building credit in Canada",
        (
            "Your credit history from another country usually does not transfer to Canada.\n\n"
            "Start with a secured or starter credit card, keep usage under 30 percent of the limit and pay "
            "the full balance every month. Equifax and TransUnion are the two credit bureaus."
        ),
        "banking",
        "en",
        "https://www.canada.ca/en/financial-consumer-agency.html",
    ),
]


@pytest.fixture
def docs() -> list[Document]:
    return list(DOCS)


@pytest.fixture
def rng() -> np.random.Generator:
    return np.random.default_rng(42)
