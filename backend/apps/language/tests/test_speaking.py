import threading

import pytest
from django.db import connection
from rest_framework.test import APIClient

from apps.language import services
from apps.language.models import SpeakingRequest, SpeakingWeek
from apps.points.models import PointAccount, PointTransaction

URL = "/api/v1/language/speaking/requests"
BODY = {"topic": "Small talk at work", "level": "intermediate", "availability": "Weekday evenings"}


def client_for(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def post(user, key="k1"):
    return client_for(user).post(URL, BODY, format="json", HTTP_IDEMPOTENCY_KEY=key)


@pytest.mark.django_db
def test_request_spends_thirty_points_and_takes_a_slot(make_user):
    member = make_user()
    res = post(member)
    assert res.status_code == 201, res.content
    assert PointAccount.objects.get(user=member).balance == 70
    txn = PointTransaction.objects.get(user=member, rule_code="speaking_session")
    assert txn.delta == -30
    assert SpeakingWeek.objects.get().taken == 1
    slots = client_for(member).get("/api/v1/language/speaking/slots").json()
    assert slots["remaining"] == 1 and slots["price"] == 30 and slots["mine"]["status"] == "requested"


@pytest.mark.django_db
def test_same_key_replays_and_second_request_conflicts(make_user):
    member = make_user()
    first = post(member, "same")
    again = post(member, "same")
    assert again.status_code == 201 and again.json()["id"] == first.json()["id"]
    assert post(member, "other").json()["error"]["code"] == "already_requested"
    assert PointAccount.objects.get(user=member).balance == 70


@pytest.mark.django_db
def test_insufficient_points_leaves_the_slot_free(make_user):
    member = make_user()
    PointAccount.objects.filter(user=member).update(balance=10)
    res = post(member)
    assert res.status_code == 402 and res.json()["error"]["code"] == "insufficient_points"
    assert SpeakingWeek.objects.get().taken == 0 and not SpeakingRequest.objects.exists()


@pytest.mark.django_db
def test_missing_idempotency_key(make_user):
    res = client_for(make_user()).post(URL, BODY, format="json")
    assert res.status_code == 400 and res.json()["error"]["code"] == "idempotency_key_required"


@pytest.mark.django_db
def test_cancel_refunds_and_frees_the_slot(make_user):
    member = make_user()
    req_id = post(member).json()["id"]
    assert client_for(member).delete(f"{URL}/{req_id}").status_code == 204
    assert PointAccount.objects.get(user=member).balance == 100
    refund = PointTransaction.objects.get(user=member, rule_code="speaking_refund")
    assert refund.delta == 30
    assert SpeakingWeek.objects.get().taken == 0
    assert PointAccount.objects.get(user=member).lifetime_earned == 100  # refunds don't count as earnings


@pytest.mark.django_db
def test_expiry_refunds_after_a_week(make_user):
    from datetime import timedelta

    from django.utils import timezone

    member = make_user()
    post(member)
    SpeakingRequest.objects.update(created_at=timezone.now() - timedelta(days=8))
    assert services.expire_stale() == 1
    assert SpeakingRequest.objects.get().status == "expired"
    assert PointAccount.objects.get(user=member).balance == 100 and SpeakingWeek.objects.get().taken == 0


@pytest.mark.django_db
def test_matched_requests_cannot_be_cancelled_by_the_member(make_user):
    member = make_user()
    req = SpeakingRequest.objects.get(pk=post(member).json()["id"])
    services.assign(req, partner_name="A volunteer")
    res = client_for(member).delete(f"{URL}/{req.pk}")
    assert res.status_code == 409 and res.json()["error"]["code"] == "not_cancellable"


@pytest.mark.slow
@pytest.mark.django_db(transaction=True)
def test_eight_members_race_for_two_slots(make_user):
    members = [make_user() for _ in range(8)]
    results: list[int] = []
    barrier = threading.Barrier(len(members))

    def attempt(user):
        try:
            barrier.wait()
            results.append(post(user, f"race-{user.pk}").status_code)
        finally:
            connection.close()

    threads = [threading.Thread(target=attempt, args=(m,)) for m in members]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert sorted(results) == [201, 201] + [409] * 6
    assert SpeakingWeek.objects.get().taken == 2
    assert PointTransaction.objects.filter(rule_code="speaking_session").count() == 2
