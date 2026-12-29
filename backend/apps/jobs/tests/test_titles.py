"""Job titles prefer a Chinese translation and otherwise retain the original."""

import json

import pytest
from django.core.cache import cache

from agent_runtime.types import LLMResponse
from apps.core import translate
from apps.core.models import TermTranslation
from apps.jobs import titles
from apps.jobs.tests.test_api import board, get, post  # noqa: F401  (board is a fixture)

pytestmark = pytest.mark.django_db

ZH = {"software engineer 1": "软件工程师 1", "data analyst": "数据分析师", "java developer": "Java 开发工程师"}


class TitleLLM:
    available = True

    def __init__(self):
        self.calls = 0

    def complete(self, system, messages, *, max_tokens=800, **_):
        self.calls += 1
        sent = json.loads(messages[-1]["content"])
        out = [ZH.get(t, t) for t in sent]  # unknown titles come back untranslated
        return LLMResponse(text=json.dumps({"texts": out}, ensure_ascii=False), finish_reason="stop")


@pytest.fixture(autouse=True)
def _setup(monkeypatch):
    cache.clear()
    monkeypatch.setattr(translate, "budget_allows", lambda: True)


def test_the_chinese_site_prefers_translations_and_falls_back_to_original(board, monkeypatch):  # noqa: F811
    llm = TitleLLM()
    monkeypatch.setattr(translate, "_llm", lambda: llm)
    post(board, 1)
    post(board, 2, title="Data Analyst")
    post(board, 3, title="Data  analyst")  # same title, other spacing: translated once
    post(board, 4, title="Forklift Operator")  # the model echoes it: rejected, tried next time
    stats = titles.fill_titles()
    assert stats == {"cached": 0, "translated": 3, "rejected": 1, "deferred": 0} and llm.calls == 1

    zh = get("", lang="zh").json()["results"]
    assert [j["title"] for j in zh] == ["软件工程师 1", "数据分析师", "数据分析师", "Forklift Operator"]
    assert [j["title_lang"] for j in zh] == ["zh", "zh", "zh", "en"]
    assert all(j["location"] == "安大略省多伦多" for j in zh)
    summary = get("/summary", lang="zh").json()
    assert summary["total"] == 4 and summary["categories"][0]["latest"] == zh
    assert get("/summary", lang="en").json()["categories"][0]["latest"][0]["title"] == "Software Engineer 1"
    en = get("", lang="en").json()["results"]
    assert len(en) == 4 and {j["location"] for j in en} == {"Toronto, ON"}
    assert get("", lang="zh", q="分析").json()["count"] == 2


def test_new_postings_reuse_cached_titles_without_a_model_call(board, monkeypatch):  # noqa: F811
    TermTranslation.objects.create(kind="title", key="data analyst", lang="zh", text="数据分析师")
    llm = TitleLLM()
    monkeypatch.setattr(translate, "_llm", lambda: llm)
    post(board, 5, title="Data Analyst")
    assert titles.fill_titles()["cached"] == 1 and llm.calls == 0


def test_titles_wait_when_translation_has_spent_its_budget(board, monkeypatch):  # noqa: F811
    monkeypatch.setattr(translate, "budget_allows", lambda: False)
    monkeypatch.setattr(translate, "_llm", lambda: TitleLLM())
    post(board, 6, title="Java Developer")
    assert titles.fill_titles()["deferred"] == 1
    assert get("", lang="zh").json()["results"][0]["title"] == "Java Developer"


def test_staff_correct_a_title_for_every_posting_that_has_it(board, django_capture_on_commit_callbacks):  # noqa: F811
    a, b = post(board, 7, title="Data Analyst", title_zh="数据分析员"), post(board, 8, title="data analyst")
    term = TermTranslation.objects.create(kind="title", key="data analyst", lang="zh", text="数据分析师")
    assert get("/summary", lang="zh").json()["categories"][0]["latest"][0]["title"] == "数据分析员"
    with django_capture_on_commit_callbacks(execute=True):
        assert titles.correct(term) == 2
    assert get("/summary", lang="zh").json()["categories"][0]["latest"][0]["title"] == "数据分析师"
    a.refresh_from_db()
    b.refresh_from_db()
    assert a.title_zh == b.title_zh == "数据分析师"
    assert TermTranslation.objects.get().by == "human"
