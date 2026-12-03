import jwt
import pytest
from rest_framework.test import APIClient

pytestmark = pytest.mark.django_db

SECRET = "test-only-shortloop-secret-at-least-32-bytes"


@pytest.fixture
def shortloop(settings):
    settings.SHORTLOOP = {**settings.SHORTLOOP, "TOKEN_SECRET": SECRET}
    return settings.SHORTLOOP


def test_member_gets_a_short_lived_scoped_token(make_user, shortloop):
    user = make_user()
    client = APIClient()
    client.force_authenticate(user)
    res = client.post("/api/v1/media/token")
    assert res.status_code == 200, res.content
    claims = jwt.decode(res.data["token"], SECRET, algorithms=["HS256"], audience="shortloop", issuer="coan")
    assert claims["sub"] == str(user.pk)
    assert claims["name"] == user.username
    assert claims["mod"] is False
    assert claims["avatar"].startswith("http")
    assert claims["exp"] - claims["iat"] == res.data["expires_in"] <= 900


def test_moderator_claim_follows_role(make_user, shortloop):
    staff = make_user(is_staff=True)
    client = APIClient()
    client.force_authenticate(staff)
    claims = jwt.decode(client.post("/api/v1/media/token").data["token"], SECRET, algorithms=["HS256"], audience="shortloop")
    assert claims["mod"] is True


def test_token_cannot_be_used_as_a_coan_token(make_user, shortloop):
    """The delegated token is signed with a different key and audience, so COAN rejects it."""
    user = make_user()
    client = APIClient()
    client.force_authenticate(user)
    token = client.post("/api/v1/media/token").data["token"]
    anon = APIClient()
    anon.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    assert anon.get("/api/v1/me").status_code == 401


def test_anonymous_and_unconfigured_requests_fail(make_user, settings):
    assert APIClient().post("/api/v1/media/token").status_code == 401
    settings.SHORTLOOP = {**settings.SHORTLOOP, "TOKEN_SECRET": ""}
    client = APIClient()
    client.force_authenticate(make_user())
    assert client.post("/api/v1/media/token").status_code == 503
