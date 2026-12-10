import pytest
from django.core import mail
from rest_framework.test import APIClient

from apps.core.exceptions import Conflict, DomainError
from apps.mentorship import services
from apps.mentorship.models import Match, MentorshipProfile

pytestmark = pytest.mark.django_db

PROFILE = {
    "headline": "Engineer",
    "education": "bachelor",
    "occupation": "Engineer",
    "industry": "tech",
    "age_range": "25_34",
    "city": "Toronto",
    "languages": ["zh"],
    "offers": ["resume"],
    "needs": ["resume"],
    "bio": "Hi",
    "contact_method": "wechat",
    "contact_value": "wx123",
    "capacity": 2,
    "public_consent": True,
}


def test_mentee_can_only_have_one_active_mentor(make_user):
    m1, m2, mentee = make_user(), make_user(), make_user()
    p1, _ = services.upsert_profile(m1, "mentor", PROFILE)
    p2, _ = services.upsert_profile(m2, "mentor", PROFILE)
    services.upsert_profile(mentee, "mentee", PROFILE)
    r1 = services.request_mentor(mentee, p1, "Hello")
    r2 = services.request_mentor(mentee, p2, "Hello")
    services.respond(m1, r1.pk, accept=True)
    r2.refresh_from_db()
    assert r2.status == "withdrawn"
    with pytest.raises(Conflict):
        services.request_mentor(mentee, p2, "Again")
    assert Match.objects.filter(mentee_profile__user=mentee, status="active").count() == 1


def test_points_for_signup_and_match(make_user):
    mentor, mentee = make_user(), make_user()
    p, _ = services.upsert_profile(mentor, "mentor", PROFILE)
    services.upsert_profile(mentee, "mentee", PROFILE)
    services.respond(mentor, services.request_mentor(mentee, p, "Hi").pk, accept=True)
    mentor.point_account.refresh_from_db()
    mentee.point_account.refresh_from_db()
    assert mentor.point_account.balance == 100 + 50 + 50
    assert mentee.point_account.balance == 100 + 20 + 50


def test_contact_details_are_encrypted_at_rest(make_user):
    from django.db import connection

    profile, _ = services.upsert_profile(make_user(), "mentor", PROFILE)
    with connection.cursor() as cur:
        cur.execute("SELECT contact_value FROM mentorship_mentorshipprofile WHERE id = %s", [profile.pk])
        raw = cur.fetchone()[0]
    assert raw != "wx123" and raw.startswith("gAAAA")


def test_new_profile_needs_public_consent(make_user):
    with pytest.raises(DomainError) as exc:
        services.upsert_profile(make_user(), "mentee", {**PROFILE, "public_consent": False})
    assert exc.value.code == "public_consent_required"


def test_application_sets_public_nickname_and_cartoon_avatar(make_user):
    user = make_user()
    services.upsert_profile(user, "mentee", {**PROFILE, "display_name": "小林", "avatar_preset": "peep-07"})
    user.refresh_from_db()
    assert user.display_name == "小林"
    assert user.avatar_url == "/avatars/peep-07.svg"


def test_public_directory_shows_only_listed_profiles_and_never_contact(make_user):
    listed, unlisted = make_user(), make_user()
    services.upsert_profile(listed, "mentee", {**PROFILE, "headline": "Looking for resume help"})
    MentorshipProfile.objects.create(
        user=unlisted,
        role="mentee",
        headline="Hidden",
        education="bachelor",
        occupation="x",
        industry="tech",
        age_range="25_34",
        city="Toronto",
        bio="x",
        contact_method="wechat",
        contact_value="secret",
    )
    res = APIClient().get("/api/v1/mentorship/people?role=mentee")
    assert res.status_code == 200
    cards = res.json()["results"]
    assert [c["headline"] for c in cards] == ["Looking for resume help"]
    card = cards[0]
    for private in ("contact_value", "contact_method", "gender", "age_range", "immigration_status", "education"):
        assert private not in card
    assert card["topics"] == ["resume"] and card["user"]["avatar"] is None  # no avatar chosen: a monogram
    assert "wx123" not in res.content.decode()


def test_coordinator_match_emails_both_with_partner_contact(make_user, django_capture_on_commit_callbacks):
    coordinator = make_user(is_staff=True)
    mentor, mentee = make_user(), make_user()
    mp, _ = services.upsert_profile(mentor, "mentor", {**PROFILE, "contact_value": "mentor-wechat"})
    ep, _ = services.upsert_profile(mentee, "mentee", {**PROFILE, "contact_value": "mentee-wechat"})
    mail.outbox.clear()
    with django_capture_on_commit_callbacks(execute=True):
        match = services.staff_match(mp.pk, ep.pk, by=coordinator)
    assert match.arranged_by == coordinator and match.status == "active"
    by_recipient = {m.to[0]: m.body for m in mail.outbox}
    assert "mentee-wechat" in by_recipient[mentor.email]
    assert "mentor-wechat" in by_recipient[mentee.email]
    # The mentee is no longer listed as looking for a mentor
    assert not APIClient().get("/api/v1/mentorship/people?role=mentee").json()["results"]


def test_only_coordinators_can_arrange_matches(make_user):
    mp, _ = services.upsert_profile(make_user(), "mentor", PROFILE)
    ep, _ = services.upsert_profile(make_user(), "mentee", PROFILE)
    with pytest.raises(DomainError):
        services.staff_match(mp.pk, ep.pk, by=make_user())


def test_sample_profiles_are_labelled_and_cannot_be_requested(make_user):
    sample_user, mentee = make_user(), make_user()
    sample, _ = services.upsert_profile(sample_user, "mentor", PROFILE)
    MentorshipProfile.objects.filter(pk=sample.pk).update(is_sample=True)
    sample.refresh_from_db()
    services.upsert_profile(mentee, "mentee", PROFILE)
    card = APIClient().get("/api/v1/mentorship/people?role=mentor").json()["results"][0]
    assert card["demo"] is True
    with pytest.raises(DomainError):
        services.request_mentor(mentee, sample, "Hello")


def test_age_range_can_be_left_undisclosed(make_user):
    profile, _ = services.upsert_profile(make_user(), "mentee", {**PROFILE, "age_range": "undisclosed"})
    assert profile.age_range == "undisclosed"
