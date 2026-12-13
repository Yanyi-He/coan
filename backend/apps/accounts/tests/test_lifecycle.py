"""Downloading your data and closing your account (apps.accounts.lifecycle)."""

import json

import pytest
from django.contrib.auth import get_user_model
from django.db.models import Sum
from rest_framework.test import APIClient

from apps.accounts import lifecycle
from apps.agent.models import AgentSession
from apps.core.exceptions import DomainError
from apps.forum import services as forum
from apps.forum.models import Comment, Community, ContentStatus, Post
from apps.mentorship.models import Match, MentorshipProfile
from apps.messaging import services as messaging
from apps.messaging.models import Message
from apps.points.models import PointAccount, PointTransaction
from apps.shop import services as shop
from apps.shop.models import Product, Redemption

pytestmark = pytest.mark.django_db
PASSWORD = "a-strong-password-1"  # conftest.make_user


def client_for(user) -> APIClient:
    c = APIClient()
    c.force_authenticate(user)
    return c


@pytest.fixture
def community():
    return Community.objects.create(slug="life", name={"en": "Life", "zh": "生活"})


@pytest.fixture
def product():
    return Product.objects.create(
        slug="resume-review",
        name={"en": "Review"},
        description={"en": "x"},
        category="service",
        points_price=30,
        stock=5,
        per_user_limit=2,
    )


def profile(user, role, **extra):
    return MentorshipProfile.objects.create(
        user=user,
        role=role,
        headline="Data analyst",
        bio="Ten years in retail analytics.",
        city="Toronto",
        contact_method="email",
        contact_value="private@example.com",
        is_open=True,
        **extra,
    )


def ledger_balances(user) -> bool:
    total = PointTransaction.objects.filter(user=user).aggregate(s=Sum("delta"))["s"] or 0
    return PointAccount.objects.get(user=user).balance == total


def test_export_holds_the_members_own_data_and_nobody_elses(make_user, community):
    me, other = make_user(display_name="Lin"), make_user(display_name="Other")
    post = forum.create_post(me, community=community, title="Winter tips", body="Layers.")
    forum.create_comment(other, post=post, body="Thanks!")
    convo = messaging.get_or_create_conversation(me, other)
    messaging.send_message(me, convo, "Hello from me")
    messaging.send_message(other, convo, "Hello from them")
    profile(me, "mentor")

    data = lifecycle.export_account(me)
    json.dumps(data)  # plain JSON throughout
    assert data["account"]["email"] == me.email
    assert [p["title"] for p in data["forum"]["posts"]] == ["Winter tips"]
    assert data["forum"]["comments"] == []  # the other member's comment is theirs
    assert [m["body"] for m in data["messages_sent"]] == ["Hello from me"]
    assert data["mentorship_profiles"][0]["contact_value"] == "private@example.com"
    assert data["points"]["balance"] == PointAccount.objects.get(user=me).balance


def test_export_is_a_download_for_the_signed_in_member(make_user):
    me = make_user()
    res = client_for(me).get("/api/v1/me/export")
    assert res.status_code == 200
    assert res["Content-Disposition"].startswith('attachment; filename="coan-account-')
    assert res["Cache-Control"] == "no-store"
    assert json.loads(res.content)["account"]["username"] == me.username
    assert APIClient().get("/api/v1/me/export").status_code in (401, 403)


def test_closing_an_account_keeps_the_ledger_and_removes_personal_data(make_user, community, product):
    me, other = make_user(display_name="Lin", bio="Hi"), make_user()
    order = shop.redeem(me, product, idempotency_key="k1")  # open order: refunded on close
    post = forum.create_post(me, community=community, title="Winter tips", body="Layers.")
    reply = forum.create_comment(other, post=post, body="Thanks!")
    mine = forum.create_comment(me, post=post, body="You're welcome", parent=reply)
    convo = messaging.get_or_create_conversation(me, other)
    messaging.send_message(me, convo, "My phone is 416-555-0100")
    messaging.send_message(other, convo, "Got it")
    mentor = profile(me, "mentor")
    mentee = profile(other, "mentee")
    match = Match.objects.create(mentor_profile=mentor, mentee_profile=mentee, status=Match.Status.ACTIVE)
    lone = profile(me, "mentee")  # no match: deleted outright
    AgentSession.objects.create(user=me, lang="en", title="SIN")

    res = client_for(me).post("/api/v1/me/delete", {"password": PASSWORD}, format="json")
    assert res.status_code == 204, res.content

    me.refresh_from_db()
    assert me.username == f"deleted-{me.pk}" and me.email.endswith("@deleted.invalid")
    assert (me.display_name, me.bio, me.is_active, me.has_usable_password()) == ("", "", False, False)
    assert me.deleted_at is not None

    # Ledger: the refund is recorded and every balance still equals the sum of its deltas
    assert Redemption.objects.get(pk=order.pk).status == Redemption.Status.CANCELLED
    assert ledger_balances(me) and ledger_balances(other)
    assert PointTransaction.objects.filter(user=me, rule_code="redemption_refund").count() == 1

    # Mentorship contact details are gone at once; the matched profile stays only as an empty shell
    mentor.refresh_from_db()
    assert (mentor.contact_value, mentor.bio, mentor.is_open, mentor.public_consent_at) == ("", "", False, None)
    assert Match.objects.get(pk=match.pk).status == Match.Status.ENDED
    assert not MentorshipProfile.objects.filter(pk=lone.pk).exists()

    # Threads stay readable without the member's words; their private messages are deleted
    post.refresh_from_db()
    assert (post.status, post.title, post.body) == (ContentStatus.DELETED, "", "")
    assert Comment.objects.get(pk=mine.pk).body == ""
    assert Comment.objects.get(pk=reply.pk).body == "Thanks!"
    assert list(Message.objects.values_list("body", flat=True)) == ["Got it"]
    assert not AgentSession.objects.filter(user=me).exists()


def test_a_closed_account_frees_its_email_and_shows_as_deleted(make_user, community):
    me = make_user(email="lin@example.com", username="lin")
    post = forum.create_post(me, community=community, title="Hello", body="")
    lifecycle.delete_account(me, password=PASSWORD)
    login = APIClient().post("/api/v1/auth/login", {"username": "lin", "password": PASSWORD}, format="json")
    assert login.status_code in (400, 401)
    again = make_user(email="lin@example.com", username="lin")  # the unique constraints allow it
    assert again.pk != me.pk
    from apps.core.names import display_name_for

    author = get_user_model().objects.get(pk=Post.objects.get(pk=post.pk).author_id)
    assert display_name_for(author, "en") == "Deleted member"
    assert display_name_for(author, "zh") == "已注销用户"


def test_closing_needs_the_password_and_staff_close_through_an_admin(make_user, staff):
    me = make_user()
    res = client_for(me).post("/api/v1/me/delete", {"password": "wrong"}, format="json")
    assert res.status_code == 400 and res.data["error"]["code"] == "wrong_password"
    me.refresh_from_db()
    assert me.is_active
    with pytest.raises(DomainError):
        lifecycle.delete_account(staff, password=PASSWORD)
