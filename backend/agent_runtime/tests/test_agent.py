import numpy as np

from agent_runtime.agent import SettlementAgent
from agent_runtime.llm import OfflineLLM
from agent_runtime.policy import LinearThompsonSampling
from agent_runtime.retrieval import HybridRetriever
from agent_runtime.tools import QUERY_PARAM, TOPIC_PARAM, ToolRegistry
from agent_runtime.types import UserContext


class FixedArm(LinearThompsonSampling):
    def __init__(self, arm, **kw):
        super().__init__(**kw)
        self._arm = arm

    def select(self, x, rng=None):
        d = super().select(x, rng)
        return type(d)(self._arm, d.probs[self._arm], d.probs, d.expected)


def make_agent(docs, arm=None):
    tools = ToolRegistry()
    tools.register(
        "search_events",
        "events",
        QUERY_PARAM,
        lambda query: [
            {
                "title": "Newcomer career night",
                "text": "Nov 20 at the COAN office. Resume clinic and networking.",
                "url": "/events/career-night",
            }
        ],
    )
    tools.register(
        "find_mentors",
        "mentors",
        TOPIC_PARAM,
        lambda topic: [
            {
                "title": "Mentor: software engineer",
                "text": "Helps with job search and interviews.",
                "url": "/mentorship",
            }
        ],
    )
    tools.register("search_forum", "forum", QUERY_PARAM, lambda query: [])
    policy = FixedArm(arm) if arm else LinearThompsonSampling()
    return SettlementAgent(
        llm=OfflineLLM(), retriever=HybridRetriever(docs), policy=policy, tools=tools, rng=np.random.default_rng(1)
    )


def run(agent, query, lang="en"):
    events = list(agent.run(query, [], UserContext(lang=lang)))
    return events, events[-1].data["result"]


def test_rag_turn_streams_cites_and_logs_propensity(docs):
    events, result = run(make_agent(docs, "rag"), "How do I apply for a SIN?")
    types = [e.type for e in events]
    assert types[0] == "plan" and "retrieval" in types and types[-1] == "done"
    assert "token" in types and types.index("retrieval") < types.index("token")
    assert result.arm == "rag" and 0 < result.propensity <= 1
    assert result.citations and result.citations[0].doc_slug in {"sin", "sin-zh"}
    assert result.critic["score"] >= 0.55
    assert len(result.features) == 16


def test_chinese_question_gets_chinese_sources(docs):
    _, result = run(make_agent(docs, "rag"), "社会保险号怎么申请？", lang="zh")
    assert "社会保险号" in result.answer
    assert any(c.doc_slug == "sin-zh" for c in result.citations)


def test_tools_add_coan_resources_for_job_questions(docs):
    events, result = run(make_agent(docs, "rag_tools"), "I need help finding a job and writing a resume")
    tool_events = [e for e in events if e.type == "tool"]
    assert tool_events and tool_events[0].data["name"] in {"search_events", "find_mentors"}
    assert any(s["step"] == "tool" for s in result.steps)


def test_decompose_splits_multi_part_questions(docs):
    events, result = run(make_agent(docs, "decompose"), "How do I get OHIP and also build credit?")
    sub = next(e for e in events if e.type == "subquestions")
    assert len(sub.data["items"]) == 2
    assert {c.doc_slug for c in result.citations} >= {"ohip", "credit"}


def test_clarify_and_direct_skip_retrieval(docs):
    for arm in ("clarify", "direct"):
        events, result = run(make_agent(docs, arm), "help")
        assert not any(e.type == "retrieval" for e in events)
        assert result.citations == [] and result.answer
