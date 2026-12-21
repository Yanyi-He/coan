from datetime import date
from pathlib import Path

import pytest

from agent_runtime.llm import OfflineLLM
from apps.language.models import ReadingSource, WeeklyRead
from apps.language.pipeline import (
    offline,  # noqa: F401  (offline fixtures)
    text,
)
from apps.language.pipeline.feeds import parse_rss
from apps.language.pipeline.run import (
    RELEVANCE_CAP,
    build_full_text,
    is_blocked,
    monday,
    relevance,
    run_weekly,
    score,
)
from apps.language.pipeline.schemas import WeeklyPayload
from apps.language.pipeline.verify import verify_full_text, verify_guided

FEED = (Path(__file__).parent / "fixtures" / "sample_feed.xml").read_bytes()


class FeedClient:
    """Stands in for PoliteClient: serves the sample feed."""

    def __init__(self, body=FEED):
        self.body = body
        self.calls = 0

    def ensure_allowed(self, *urls):
        return None

    def request(self, method, url, **kw):
        self.calls += 1
        return type("R", (), {"content": self.body})()


def test_parse_rss_reads_full_text_and_metadata():
    items = parse_rss(FEED)
    assert len(items) == 2
    first = items[0]
    assert first.author == "Sample Writer" and first.categories == ["Environment"]
    assert first.published_at.year == 2026 and "<p>" in first.body_html


def test_paragraphs_sentences_and_difficulty():
    paragraphs = text.html_to_paragraphs(parse_rss(FEED)[0].body_html)
    assert len(paragraphs) == 10
    assert 400 <= text.word_count(paragraphs) <= 900
    assert text.split_sentences("Mr. Lee arrived. He met Dr. Chan at 9 a.m. today. Then they left!") == [
        "Mr. Lee arrived.", "He met Dr. Chan at 9 a.m. today.", "Then they left!",
    ]  # fmt: skip
    seg = text.segment(paragraphs[:2])
    assert seg[0]["id"] == "p1" and seg[0]["sentences"][0]["id"] == "p1s1"
    assert text.estimate_difficulty(paragraphs).cefr in {"B1", "B2", "C1"}


def test_html_cleanup_drops_publisher_furniture_and_captions():
    body = (
        "<p>Read more: another story about something else</p>"
        "<p>Photo from the Facebook page of a local choir. Used with permission.</p>"
        "<p>Image via Wikimedia Commons of the old harbour at dusk</p>"
        "<p>A real paragraph with enough words here.</p>"
    )
    assert text.html_to_paragraphs(body) == ["A real paragraph with enough words here."]


def test_topic_filter_and_scoring():
    good, politics = parse_rss(FEED)
    assert not is_blocked(good) and is_blocked(politics)
    assert score(good, set()) is not None
    assert score(good, {good.url}) is None  # used recently
    assert score(politics, set()) is None


@pytest.fixture
def source(db):
    return ReadingSource.objects.create(
        key="sample", name="Sample", feed_url="https://example.test/feed", mode="full_text", license="CC BY 3.0",
        attribution="This story by {author} was originally published on Sample ({url}).",
    )  # fmt: skip


def built(source):
    payload, source_text, problems, _usage = build_full_text(source, parse_rss(FEED)[0], OfflineLLM())
    return payload, source_text, problems


def test_offline_pipeline_produces_a_valid_payload(source):
    payload, _source_text, problems = built(source)
    assert problems == []
    assert payload.meta.attribution.startswith("This story by Sample Writer")
    assert all(s.zh for p in payload.paragraphs for s in p.sentences)


def _broken(payload: WeeklyPayload, **changes) -> WeeklyPayload:
    data = payload.model_dump()
    for path, value in changes.items():
        target = data
        *head, last = path.split(".")
        for key in head:
            target = target[int(key)] if key.isdigit() else target[key]
        target[int(last) if last.isdigit() else last] = value
    return WeeklyPayload.model_validate(data)


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"paragraphs.0.sentences.0.en": "A sentence that the article never contained."}, "not found in the source"),
        ({"paragraphs.0.sentences.0.zh": ""}, "missing translation"),
        ({"vocabulary.0.word": "zeppelin", "vocabulary.0.lemma": "zeppelin"}, "is not in"),
        ({"vocabulary.0.sentence_id": "p99s1"}, "unknown sentence_id"),
        ({"long_sentences.0.chunks.0.text": "Something else"}, "don't reproduce"),
        ({"quiz": []}, "quiz: 0 items"),
        ({"quiz.0.explanation_en": ""}, "quiz 1: explanation_en is missing"),
        ({"long_sentences.0.explanation_en": "这句话的主语"}, "contains Chinese"),
    ],
)
def test_verification_catches_problems(source, change, expected):
    payload, source_text, _ = built(source)
    problems = verify_full_text(_broken(payload, **change), source_text)
    assert any(expected in p for p in problems), problems


def test_guided_payload_may_not_carry_article_text(source):
    payload, _, _ = built(source)
    problems = verify_guided(payload, "headline lead")
    assert any("must not contain article paragraphs" in p for p in problems)


def test_run_weekly_publishes_and_is_idempotent(source, settings):
    settings.PUBLISH_OFFLINE_CONTENT = True
    client = FeedClient()
    obj = run_weekly(date(2026, 11, 18), "full_text", llm=OfflineLLM(), client=client)
    assert obj.status == "published" and obj.week == date(2026, 11, 16) and obj.checks["problems"] == []
    assert obj.payload["meta"]["word_count"] > 400
    again = run_weekly(date(2026, 11, 19), "full_text", llm=OfflineLLM(), client=client)
    assert again.pk == obj.pk and WeeklyRead.objects.count() == 1 and client.calls == 1


def test_placeholders_from_the_offline_model_are_never_published(source):
    obj = run_weekly(date(2026, 11, 18), "full_text", llm=OfflineLLM(), client=FeedClient())
    assert obj.status == "draft" and "offline model" in obj.checks["problems"][0]


def test_newcomer_topics_win_between_readable_articles():
    good, _politics = parse_rss(FEED)
    paragraphs = text.html_to_paragraphs(good.body_html)
    plain = relevance(good, ["Nothing in particular happens here."])
    helped = relevance(good, [*paragraphs, "Newcomers to Canada look for jobs, housing and a school."])
    assert plain < helped <= RELEVANCE_CAP


def test_failed_checks_leave_a_draft(source, monkeypatch, settings):
    from apps.language.pipeline import verify

    settings.PUBLISH_OFFLINE_CONTENT = True
    monkeypatch.setattr("apps.language.pipeline.run.verify_full_text", lambda payload, text: ["quiz: 0 items"])
    obj = run_weekly(date(2026, 11, 18), "full_text", llm=OfflineLLM(), client=FeedClient())
    assert obj.status == "draft" and obj.checks["problems"] == ["quiz: 0 items"]
    assert verify  # imported for the monkeypatch target


def test_no_source_or_no_candidate_returns_none(db):
    assert run_weekly(date(2026, 11, 18), "guided", llm=OfflineLLM(), client=FeedClient()) is None


def test_monday():
    assert monday(date(2026, 11, 22)) == date(2026, 11, 16)
