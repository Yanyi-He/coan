"""Launch gates (docs/DESIGN.md §12): verified email, the advisor's per-member cap, Turnstile, clean images."""

from io import BytesIO

import httpx
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
from rest_framework.test import APIClient

from apps.agent import services as agent
from apps.agent.models import AgentSession
from apps.core.exceptions import DomainError
from apps.forum import services as forum
from apps.forum.models import Community
from apps.messaging import services as messaging
from apps.shop import services as shop
from apps.shop.models import Product

pytestmark = pytest.mark.django_db


def client_for(user=None) -> APIClient:
    c = APIClient()
    if user is not None:
        c.force_authenticate(user)
    return c


# --- Verified email -------------------------------------------------------------------------------


def test_unverified_members_cannot_post_message_redeem_or_ask(make_user):
    member, other = make_user(email_verified_at=None), make_user()
    community = Community.objects.create(slug="life", name={"en": "Life"})
    product = Product.objects.create(
        slug="p", name={"en": "P"}, description={"en": "x"}, category="service", points_price=10, stock=3
    )
    attempts = [
        lambda: forum.create_post(member, community=community, title="Hi", body=""),
        lambda: messaging.send_message(member, messaging.get_or_create_conversation(member, other), "hi"),
        lambda: shop.redeem(member, product, idempotency_key="k"),
    ]
    for attempt in attempts:
        with pytest.raises(DomainError) as exc:
            attempt()
        assert exc.value.code == "email_unverified"

    session = AgentSession.objects.create(user=member, lang="en")
    res = client_for(member).post(f"/api/v1/agent/sessions/{session.pk}/ask", {"query": "SIN?"}, format="json")
    assert res.status_code == 403 and res.data["error"]["code"] == "email_unverified"

    # Once verified, the same actions work
    assert forum.create_post(other, community=community, title="Hi", body="").pk


# --- The settlement advisor's per-member cap ------------------------------------------------------


def test_each_member_gets_a_daily_allowance_then_offline_answers(make_user, settings, monkeypatch):
    settings.ASSISTANT_USER_DAILY_LIMIT = 1
    modes: list[bool] = []
    real = agent.build_agent
    monkeypatch.setattr(agent, "build_agent", lambda offline=False: modes.append(offline) or real(offline=True))

    user = make_user()
    session = AgentSession.objects.create(user=user, lang="en")
    first = list(agent.stream_turn(user, session, "How do I apply for a SIN?"))
    second = list(agent.stream_turn(user, session, "And a health card?"))
    assert not first[0].startswith("event: notice")
    assert second[0].startswith("event: notice") and "user_daily_limit" in second[0]
    assert modes == [False, True]  # the second answer never reaches the model

    other = make_user()  # one member's allowance does not touch another's
    list(agent.stream_turn(other, AgentSession.objects.create(user=other, lang="en"), "Banking?"))
    assert modes[-1] is False


# --- Turnstile ------------------------------------------------------------------------------------


REGISTER = {
    "email": "new@example.com",
    "username": "newcomer",
    "password": "a-strong-password-1",
    "preferred_language": "en",
    "accept_terms": True,
}


class FakeSiteverify:
    def __init__(self, success: bool | None) -> None:
        self.success, self.calls = success, []

    def __call__(self, url, data=None, timeout=None):
        self.calls.append(data)
        if self.success is None:
            raise httpx.ConnectError("down")
        return httpx.Response(200, json={"success": self.success}, request=httpx.Request("POST", url))


def test_forms_need_a_passing_check_when_turnstile_is_on(settings, monkeypatch):
    settings.TURNSTILE_SECRET_KEY = "secret"
    verify = FakeSiteverify(success=False)
    monkeypatch.setattr(httpx, "post", verify)

    res = client_for().post("/api/v1/auth/register", REGISTER, format="json")
    assert res.status_code == 400 and res.data["error"]["code"] == "challenge_required"

    res = client_for().post("/api/v1/auth/register", {**REGISTER, "turnstile_token": "t"}, format="json")
    assert res.data["error"]["code"] == "challenge_failed"
    assert verify.calls[-1]["response"] == "t" and verify.calls[-1]["secret"] == "secret"

    verify.success = None  # Cloudflare unreachable: refused, not waved through
    res = client_for().post("/api/v1/auth/register", {**REGISTER, "turnstile_token": "t"}, format="json")
    assert res.data["error"]["code"] == "challenge_failed"

    verify.success = True
    res = client_for().post("/api/v1/auth/register", {**REGISTER, "turnstile_token": "t"}, format="json")
    assert res.status_code == 201, res.content


def test_contact_form_is_checked_too(settings, monkeypatch):
    settings.TURNSTILE_SECRET_KEY = "secret"
    monkeypatch.setattr(httpx, "post", FakeSiteverify(success=False))
    body = {"name": "A", "email": "a@example.com", "topic": "general", "message": "x" * 40, "consent": True}
    res = client_for().post("/api/v1/contact/messages", body, format="json")
    assert res.status_code == 400 and res.data["error"]["code"] == "challenge_required"


def test_sign_in_asks_for_a_check_after_repeated_failures(make_user, settings, monkeypatch):
    settings.TURNSTILE_SECRET_KEY = "secret"
    settings.LOGIN_CHALLENGE_AFTER = 3
    verify = FakeSiteverify(success=True)
    monkeypatch.setattr(httpx, "post", verify)
    user = make_user(username="lin")
    client = client_for()
    for _ in range(3):
        bad = client.post("/api/v1/auth/login", {"username": "lin", "password": "nope"}, format="json")
        assert bad.status_code in (400, 401)
    assert verify.calls == []  # no check before the threshold

    good = {"username": "lin", "password": "a-strong-password-1"}
    res = client.post("/api/v1/auth/login", good, format="json")
    assert res.status_code == 400 and res.data["error"]["code"] == "challenge_required"
    res = client.post("/api/v1/auth/login", {**good, "turnstile_token": "t"}, format="json")
    assert res.status_code == 200 and user.username == "lin"
    assert client.post("/api/v1/auth/login", good, format="json").status_code == 200  # success resets the count


def test_checks_are_off_without_a_secret(settings):
    settings.TURNSTILE_SECRET_KEY = ""
    assert client_for().post("/api/v1/auth/register", REGISTER, format="json").status_code == 201


# --- Images ---------------------------------------------------------------------------------------


def jpeg_with_gps() -> bytes:
    image = Image.new("RGB", (800, 600), (40, 90, 110))
    exif = Image.Exif()
    exif[0x010F] = "PhoneMaker"  # Make
    exif[0x8825] = {1: "N", 2: (43.0, 39.0, 0.0), 3: "W", 4: (79.0, 23.0, 0.0)}  # GPSInfo
    out = BytesIO()
    image.save(out, "JPEG", exif=exif)
    return out.getvalue()


def test_avatars_are_reencoded_without_exif(make_user, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    user = make_user()
    raw = jpeg_with_gps()
    assert Image.open(BytesIO(raw)).getexif().get(0x8825)  # the fixture really carries GPS data
    upload = SimpleUploadedFile("me.jpg", raw, content_type="image/jpeg")
    res = client_for(user).post("/api/v1/me/avatar", {"avatar": upload}, format="multipart")
    assert res.status_code == 200, res.content
    user.refresh_from_db()
    assert user.avatar.name.endswith(".webp")
    with user.avatar.open("rb") as f:
        stored = Image.open(f)
        assert stored.format == "WEBP" and max(stored.size) <= 512
        assert not stored.getexif()


def test_a_renamed_file_is_not_an_image(make_user, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    fake = SimpleUploadedFile("me.jpg", b"<?php echo 'hi'; ?>" * 50, content_type="image/jpeg")
    res = client_for(make_user()).post("/api/v1/me/avatar", {"avatar": fake}, format="multipart")
    assert res.status_code == 400
