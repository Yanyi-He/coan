import pytest
from rest_framework.request import Request
from rest_framework.test import APIClient, APIRequestFactory
from rest_framework.throttling import AnonRateThrottle


@pytest.mark.django_db
def test_liveness_has_no_dependencies_and_readiness_checks_them():
    client = APIClient()
    assert client.get("/api/v1/healthz").json() == {"status": "ok"}
    ready = client.get("/api/v1/readyz")
    assert ready.status_code == 200 and ready.json() == {"status": "ok", "db": "ok", "cache": "ok"}


def test_rate_limits_count_the_visitor_the_bff_names_not_the_bff():
    bff = "172.18.0.5"
    a = Request(APIRequestFactory().get("/", HTTP_X_FORWARDED_FOR="203.0.113.7", REMOTE_ADDR=bff))
    b = Request(APIRequestFactory().get("/", HTTP_X_FORWARDED_FOR="198.51.100.2", REMOTE_ADDR=bff))
    direct = Request(APIRequestFactory().get("/", REMOTE_ADDR=bff))
    throttle = AnonRateThrottle()
    assert throttle.get_ident(a) == "203.0.113.7"
    assert throttle.get_ident(b) == "198.51.100.2"
    assert throttle.get_ident(direct) == bff
