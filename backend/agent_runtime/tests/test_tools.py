from agent_runtime.tools import QUERY_PARAM, ToolRegistry


def test_the_host_sets_the_reader_language_and_the_model_cannot():
    seen: list[str] = []
    tools = ToolRegistry()
    tools.register("search_forum", "forum", QUERY_PARAM, lambda query, lang="en": seen.append(lang) or [])
    tools.call("search_forum", {"query": "boots", "lang": "zh"}, lang="en")
    assert seen == ["en"]


def test_tools_without_a_language_parameter_still_run():
    tools = ToolRegistry()
    tools.register("search_events", "events", QUERY_PARAM, lambda query: [{"title": query}])
    assert tools.call("search_events", {"query": "tax"}, lang="zh") == [{"title": "tax"}]
