"""One language per interface: posts and comments written in the other language stay out until translated."""

import pytest
from rest_framework.test import APIClient

from apps.forum import services
from apps.forum.models import Community

pytestmark = pytest.mark.django_db

POSTS = "/api/v1/forum/posts"


@pytest.fixture
def community():
    return Community.objects.create(slug="life", name={"en": "Life", "zh": "生活"})


def translate(obj, lang: str, **fields: str) -> None:
    """Store a finished machine translation the way the translation task does."""
    obj.translations = {lang: {"f": fields, "src": obj.source_hash(), "by": "mt", "state": "done", "tries": 1}}
    obj.refresh_langs()
    obj.save(update_fields=["translations", "langs"])


def titles(client: APIClient, lang: str) -> list[str]:
    return [p["title"] for p in client.get(POSTS, {"lang": lang, "sort": "new"}).json()["results"]]


def test_a_post_appears_only_in_the_language_it_was_written_in(make_user, community):
    services.create_post(make_user(), community=community, title="冬天穿什么", body="求推荐羽绒服")
    services.create_post(make_user(), community=community, title="Winter boots", body="Which brand lasts?")
    client = APIClient()
    assert titles(client, "en") == ["Winter boots"]
    assert titles(client, "zh") == ["冬天穿什么"]


def test_the_author_sees_their_own_post_in_either_interface(make_user, community):
    author = make_user()
    services.create_post(author, community=community, title="冬天穿什么", body="求推荐羽绒服")
    client = APIClient()
    client.force_authenticate(author)
    assert titles(client, "en") == ["冬天穿什么"]


def test_a_translated_post_is_listed_with_its_translation(make_user, community):
    post = services.create_post(make_user(), community=community, title="冬天穿什么", body="求推荐羽绒服")
    translate(post, "en", title="What to wear in winter", body="Any down jacket tips?", flair="")
    row = APIClient().get(POSTS, {"lang": "en"}).json()["results"][0]
    assert (row["title"], row["machine_translated"], row["language"]) == ("What to wear in winter", True, "zh")


def test_editing_the_original_withdraws_the_old_translation(make_user, community):
    author = make_user()
    post = services.create_post(author, community=community, title="冬天穿什么", body="求推荐羽绒服")
    translate(post, "en", title="What to wear in winter", body="Any down jacket tips?", flair="")
    services.edit_post(post, author, body="求推荐雪地靴")
    post.refresh_from_db()
    assert post.langs == ["zh"]
    assert titles(APIClient(), "en") == []


def test_opening_an_untranslated_post_says_so(make_user, community):
    post = services.create_post(make_user(), community=community, title="冬天穿什么", body="求推荐羽绒服")
    res = APIClient().get(f"{POSTS}/{post.pk}", {"lang": "en"})
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "not_in_language"


def test_comments_in_the_other_language_keep_their_place_without_text(make_user, community):
    post = services.create_post(make_user(), community=community, title="Winter boots", body="Which brand lasts?")
    zh = services.create_comment(make_user(), post=post, body="我穿的是加拿大鹅")
    services.create_comment(make_user(), post=post, parent=zh, body="Same here, warm enough.")
    tree = APIClient().get(f"{POSTS}/{post.pk}/comments", {"lang": "en"}).json()["results"]
    assert tree[0]["body"] == "" and tree[0]["pending_translation"] is True
    assert tree[0]["children"][0]["body"] == "Same here, warm enough."


def test_search_finds_a_post_by_its_translation(make_user, community):
    post = services.create_post(make_user(), community=community, title="冬天穿什么", body="求推荐羽绒服")
    translate(post, "en", title="What to wear in winter", body="Any down jacket tips?", flair="")
    res = APIClient().get(POSTS, {"lang": "en", "q": "jacket", "sort": "relevance"}).json()["results"]
    assert [p["id"] for p in res] == [post.pk]


def test_a_human_translation_survives_a_new_prompt_but_not_an_edited_source(monkeypatch, make_user, community):
    from apps.core import translation

    author = make_user()
    post = services.create_post(author, community=community, title="冬天穿什么", body="求推荐羽绒服")
    translation.set_human_translation(
        post, "en", {"title": "What to wear in winter", "body": "Down jackets?", "flair": ""}
    )
    monkeypatch.setattr(translation, "PROMPT_VERSION", "2")
    post.refresh_from_db()
    assert post.text_in("title", "en") == "What to wear in winter"
    services.edit_post(post, author, body="求推荐雪地靴")
    post.refresh_from_db()
    assert post.langs == ["zh"] and post.text_in("title", "en") == ""


def test_notifications_name_the_post_in_the_reader_s_language(make_user, community):
    author = make_user()
    post = services.create_post(author, community=community, title="冬天穿什么", body="求推荐羽绒服")
    services.create_comment(make_user(), post=post, body="Try a Canada Goose outlet")
    client = APIClient()
    client.force_authenticate(author)

    def first(lang):
        return client.get("/api/v1/notifications/", {"lang": lang}).json()["results"][0]["data"]

    assert first("zh")["post_title"] == "冬天穿什么"
    untitled = first("en")
    assert untitled["post_title"] == "" and "excerpt" not in untitled  # the page shows "commented on your post"
    translate(post, "en", title="What to wear in winter", body="Down jacket tips?", flair="")
    assert first("en")["post_title"] == "What to wear in winter"
