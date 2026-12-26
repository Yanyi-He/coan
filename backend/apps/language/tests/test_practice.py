import uuid
from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.lifecycle import export_account
from apps.language.models import CoachSession, WordProgress, WordReview
from apps.language.tasks import purge_coach

pytestmark = pytest.mark.django_db
COACH = "/api/v1/language/coach"
WORDS = "/api/v1/language/words"
START = {"scenario": "bank", "lang": "zh", "consent": True}


def client(user):
    c = APIClient()
    c.force_authenticate(user)
    return c


def test_consent_ownership_history_and_replay(make_user):
    user = make_user()
    c = client(user)
    other = client(make_user())
    assert APIClient().get(COACH).status_code in (401, 403)
    assert client(make_user(email_verified_at=None)).post(COACH, START, format="json").status_code == 403
    assert c.post(COACH, {**START, "consent": False}, format="json").status_code == 400
    created = c.post(COACH, START, format="json")
    assert created.status_code == 201
    url = COACH + "/" + created.json()["id"]
    assert other.get(url).status_code == other.delete(url).status_code == 404
    assert other.get(COACH).json() == []
    body = {"number": 1, "text": "How much is a transfer? me@example.com"}
    assert other.post(url, body, format="json").status_code == 404
    result = c.post(url, body, format="json")
    assert result.status_code == 200, result.content
    assert result.json()["turns"][0]["sample"]
    assert b"example.com" not in result.content
    assert c.post(url, body, format="json").json() == result.json()
    assert c.post(url, {**body, "text": "other"}, format="json").status_code == 409
    for n in range(2, 7):
        res = c.post(url, {**body, "number": n}, format="json")
        assert res.json()["count"] == n
    assert res.json()["turns"][-1]["remember"]
    assert c.post(url, {**body, "number": 7}, format="json").status_code == 400
    assert len(export_account(user)["coach_sessions"]) == 1
    assert c.delete(url).status_code == 204
    assert c.get(url).status_code == 404


def test_purge_and_quota_survive_deletion(make_user, settings):
    settings.COACH_PER_DAY = 1
    user = make_user()
    c = client(user)
    assert c.post(COACH, START, format="json").status_code == 201
    CoachSession.objects.update(created_at=timezone.now() - timedelta(days=30))
    assert not c.get(COACH).json()
    assert not export_account(user)["coach_sessions"]
    assert purge_coach() == 1
    assert c.post(COACH, START, format="json").status_code == 429


def test_late_reply_cannot_restore_deleted_session(make_user, monkeypatch):
    c = client(make_user())
    url = COACH + "/" + c.post(COACH, START, format="json").json()["id"]
    data = {"text": "Thanks", "number": 1}

    def late(*args):
        assert c.post(url, data, format="json").status_code == 409
        assert c.delete(url).status_code == 204
        return {"reply": "hello"}

    monkeypatch.setattr("apps.language.practice.generate", late)
    assert c.post(url, data, format="json").status_code == 409
    assert not CoachSession.objects.exists()


def test_words_merge_and_validate(make_user):
    user = make_user()
    c = client(user)
    event = dict(word="commit", event_id=str(uuid.uuid4()), at=timezone.now().isoformat(), mode="meaning", rating=3)
    card = dict(
        word="commit",
        due=event["at"],
        last_review=event["at"],
        reps=1,
        stability=1,
        difficulty=3,
        state=1,
        lapses=0,
        scheduled_days=1,
        elapsed_days=0,
        learning_steps=1,
    )

    def sync(e):
        return c.post(WORDS, {"events": [e], "cards": [card]}, format="json")

    assert sync(event).status_code == 200
    assert len(sync(event).json()) == 1
    assert WordProgress.objects.get().card["reps"] == 1
    assert len(sync({**event, "event_id": str(uuid.uuid4()), "mode": "spelling"}).json()) == 2
    assert sync({**event, "rating": 5}).status_code == 400
    assert sync({**event, "word": "not-in-set"}).status_code == 400
    assert client(make_user()).get(WORDS).json() == []
    assert WordReview.objects.count() == 2
    assert len(export_account(user)["word_progress"][0]["reviews"]) == 2


def test_account_closure_and_stale_session(make_user):
    from apps.accounts.lifecycle import delete_account
    from apps.core.models import DailyCount

    user = make_user()
    c = client(user)
    assert c.post(COACH, START, format="json").status_code == 201
    event = dict(word="branch", event_id=str(uuid.uuid4()), at=timezone.now().isoformat(), mode="spelling", rating=2)
    payload = {"events": [event], "cards": []}
    old = WORDS + "?member=" + str(user.pk + 1)
    assert c.post(old, payload, format="json").status_code == 409
    assert c.get(old).status_code == 409
    assert not WordReview.objects.exists()
    assert c.post(WORDS, payload, format="json").status_code == 200
    delete_account(user, password="a-strong-password-1")
    assert not CoachSession.objects.exists()
    assert not WordReview.objects.exists()
    assert not WordProgress.objects.exists()
    assert not DailyCount.objects.filter(key=f"coach.{user.pk}").exists()


def test_full_deck_sync_is_batched_isolated_and_idempotent(make_user, django_assert_max_num_queries):
    from apps.language.practice import WORDS as terms

    assert len(set(terms)) == len(terms) == 1000
    user = make_user()
    c = client(user)
    old = WordProgress.objects.create(user=user, word="reference", deck="legacy")
    now = timezone.now()
    WordReview.objects.create(progress=old, at=now, rating=1, mode="meaning", event_id=uuid.uuid4())
    assert c.get(WORDS).json() == []
    for i in range(0, 1000, 250):
        events = [
            dict(word=w, at=now.isoformat(), rating=3, mode="spelling", event_id=str(uuid.uuid4()))
            for w in terms[i : i + 250]
        ]
        data = {"events": events, "cards": []}
        with django_assert_max_num_queries(16):
            result = c.post(WORDS + "?changed=1", data, format="json")
        assert result.status_code == 200
        assert {r["word"] for r in result.json()} == set(terms[i : i + 250])
    assert len(c.post(WORDS + "?changed=1", data, format="json").json()) == 250
    assert len(c.get(WORDS).json()) == 1000
    assert WordReview.objects.count() == 1001
    with django_assert_max_num_queries(65):
        exported = export_account(user)["word_progress"]
    assert len(exported) == 1001
    assert {e["deck"] for e in exported if e["word"] == "reference"} == {"legacy", "sde"}
    assert c.post(WORDS, {"events": [*events, events[0]], "cards": []}, format="json").status_code == 400


def test_coach_rejects_stale_account_before_quota_or_model_call(make_user):
    user = make_user()
    c = client(user)
    old = f"?member={user.pk + 1}"
    assert c.get(COACH + old).status_code == 409
    assert c.post(COACH + old, START, format="json").status_code == 409
    assert not CoachSession.objects.exists()
    response = c.post(f"{COACH}?member={user.pk}", START, format="json")
    assert response.status_code == 201
    detail = COACH + "/" + response.json()["id"] + old
    assert c.post(detail, {"text": "Hello", "number": 1}, format="json").status_code == 409
    assert c.get(detail).status_code == 409
    assert c.delete(detail).status_code == 409
    assert CoachSession.objects.get().turns == []


@pytest.mark.parametrize("path", [COACH, WORDS])
def test_private_practice_responses_cannot_be_cached(make_user, path):
    res = client(make_user()).get(path)
    assert res.status_code == 200
    assert "no-store" in res["Cache-Control"] and "private" in res["Cache-Control"]
