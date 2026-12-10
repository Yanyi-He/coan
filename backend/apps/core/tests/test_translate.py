"""Machine translation of member content (apps.core.translate)."""

import json

import pytest

from agent_runtime.gateway import BudgetExceeded
from agent_runtime.types import LLMResponse
from apps.core import translate
from apps.core.translation import set_human_translation
from apps.forum import services as forum
from apps.forum.models import Community, Post

pytestmark = pytest.mark.django_db

DICTIONARY = {
    "冬天穿什么": "What to wear in winter",
    "求推荐羽绒服，联系 ⟦0⟧": "Any down jacket tips? Reach me at ⟦0⟧",
    "": "",
}


class FakeLLM:
    """Translates from a fixed dictionary and records what it was sent."""

    available = True

    def __init__(self, reply=None):
        self.sent: list[list[str]] = []
        self.reply = reply

    def complete(self, system, messages, *, max_tokens=800, **_):
        texts = json.loads(messages[-1]["content"])
        self.sent.append(texts)
        out = self.reply(texts) if self.reply else [DICTIONARY.get(t, t) for t in texts]
        return LLMResponse(text=json.dumps({"texts": out}, ensure_ascii=False), finish_reason="stop")


@pytest.fixture
def community():
    return Community.objects.create(slug="life", name={"en": "Life", "zh": "生活"})


@pytest.fixture
def budget(monkeypatch):
    monkeypatch.setattr(translate, "budget_allows", lambda: True)


@pytest.fixture
def post(make_user, community):
    return forum.create_post(
        make_user(), community=community, title="冬天穿什么", body="求推荐羽绒服，联系 lina@example.com"
    )


def test_contact_details_links_and_code_never_reach_the_model():
    slots: list[str] = []
    text = "Email a@b.ca or call 416-555-0199, see https://coan.example/x and `make up`."
    hidden = translate.protect(text, slots)
    assert "a@b.ca" not in hidden and "416" not in hidden and "https" not in hidden and "make up" not in hidden
    assert translate.restore(hidden, slots) == text


def test_long_bodies_are_split_at_paragraphs_within_the_limit():
    body = "\n\n".join(["段落" * 200] * 5)
    pieces = translate.split_paragraphs(body, 900)
    assert "".join(pieces) == body
    assert all(len(p) <= 900 for p in pieces)


@pytest.mark.parametrize(
    ("source", "out", "target"),
    [
        ("冬天穿什么衣服比较暖和", "冬天穿什么衣服比较暖和", "en"),  # returned untranslated
        ("Reach me at ⟦0⟧ any time this week", "这周随时联系我", "zh"),  # lost a placeholder
        ("Which winter boots last the longest here?", "Which winter boots last the longest here?", "zh"),
    ],
)
def test_bad_translations_are_rejected(source, out, target):
    with pytest.raises(translate.TranslationRejected):
        translate.check(source, out, target)


def test_a_post_is_translated_and_then_listed_in_the_other_language(monkeypatch, budget, post):
    llm = FakeLLM()
    monkeypatch.setattr(translate, "_llm", lambda: llm)
    assert translate.run("forum.post", post.pk, "en") == "done"
    post.refresh_from_db()
    assert post.langs == ["en", "zh"]
    assert post.text_in("title", "en") == "What to wear in winter"
    assert post.text_in("body", "en") == "Any down jacket tips? Reach me at lina@example.com"
    assert post.machine_translated("en")
    assert all("lina@example.com" not in t for batch in llm.sent for t in batch)
    assert translate.run("forum.post", post.pk, "en") == "fresh"  # nothing is translated twice


def test_translation_waits_when_its_budget_is_spent(monkeypatch, post):
    monkeypatch.setattr(translate, "budget_allows", lambda: False)
    monkeypatch.setattr(translate, "_llm", lambda: FakeLLM())
    assert translate.run("forum.post", post.pk, "en") == "deferred"
    post.refresh_from_db()
    assert post.langs == ["zh"] and post.translations["en"]["state"] == "pending"


def test_the_site_spend_cap_defers_too(monkeypatch, budget, post):
    def over(*_, **__):
        raise BudgetExceeded("spend")

    monkeypatch.setattr(translate, "translate_fields", over)
    monkeypatch.setattr(translate, "_llm", lambda: FakeLLM())
    assert translate.run("forum.post", post.pk, "en") == "deferred"


def test_three_failed_checks_leave_the_item_for_staff(monkeypatch, budget, post):
    monkeypatch.setattr(translate, "_llm", lambda: FakeLLM(reply=lambda texts: texts))  # echoes the Chinese
    assert [translate.run("forum.post", post.pk, "en") for _ in range(4)] == [
        "pending",
        "pending",
        "failed",
        "needs_staff",
    ]
    post.refresh_from_db()
    assert post.langs == ["zh"]


def test_an_edit_during_translation_discards_the_result(monkeypatch, budget, post):
    def edit_midway(texts):
        Post.objects.filter(pk=post.pk).update(body="改成求推荐雪地靴")
        return [DICTIONARY.get(t, t) for t in texts]

    monkeypatch.setattr(translate, "_llm", lambda: FakeLLM(reply=edit_midway))
    assert translate.run("forum.post", post.pk, "en") == "stale"


def test_a_person_s_translation_is_never_overwritten(monkeypatch, budget, post):
    set_human_translation(post, "en", {"title": "Winter clothes?", "body": "Down jackets", "flair": ""})
    monkeypatch.setattr(translate, "_llm", lambda: FakeLLM())
    assert translate.run("forum.post", post.pk, "en") == "fresh"
    post.refresh_from_db()
    assert post.text_in("title", "en") == "Winter clothes?"


def test_saving_a_post_queues_its_translation(django_capture_on_commit_callbacks, make_user, community, monkeypatch):
    sent = []
    monkeypatch.setattr(translate.outbox, "publish", lambda task, *args, **kw: sent.append((task, args)))
    forum.create_post(make_user(), community=community, title="Winter boots", body="Which brand lasts?")
    assert sent == [("core.translate_item", ("forum.post", Post.objects.get().pk, "zh"))]


def test_the_backlog_sweep_requeues_waiting_items(monkeypatch, post):
    sent = []
    monkeypatch.setattr(translate.outbox, "publish", lambda task, *args, **kw: sent.append(args))
    assert translate.backlog(limit=10) == 1
    assert sent == [("forum.post", post.pk, "en")]


def test_staff_edit_a_translation_in_the_admin_and_it_counts_as_a_person_s(client, make_user, post, monkeypatch):
    monkeypatch.setattr(translate.outbox, "publish", lambda *a, **k: None)
    staff = make_user()
    staff.is_staff = staff.is_superuser = True
    staff.save()
    client.force_login(staff)
    url = f"/django-admin/forum/post/{post.pk}/change/"
    page = client.get(url)
    assert page.status_code == 200 and b"Translation into en" in page.content
    form = page.context["adminform"].form
    data = {k: v for k, v in form.initial.items() if v is not None and not isinstance(v, (list, dict))}
    data.update(
        community=post.community_id,
        author=post.author_id,
        tr_title="What should I wear in winter?",
        tr_body="Down jacket recommendations, please.",
        tr_flair="",
    )
    res = client.post(url, data)
    assert res.status_code == 302, res.content[:2000]
    post.refresh_from_db()
    assert post.langs == ["en", "zh"] and post.translations["en"]["by"] == "human"
    assert post.text_in("title", "en") == "What should I wear in winter?"
