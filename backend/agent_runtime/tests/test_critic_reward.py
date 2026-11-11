from agent_runtime.critic import evaluate
from agent_runtime.dpo import LoggedTurn, preference_pairs
from agent_runtime.retrieval import chunk_documents
from agent_runtime.reward import RewardSignals, compute_reward


def test_grounded_answer_scores_higher_than_fabricated(docs):
    passages = chunk_documents([d for d in docs if d.slug == "ohip"])
    grounded = "Ontario removed the three-month waiting period for OHIP coverage [1]. Apply in person at a ServiceOntario centre with proof of status [2]."
    invented = (
        "You must wait six months and pay a 500 dollar registration fee for OHIP. Only citizens qualify for coverage."
    )
    assert evaluate(grounded, passages).score > 0.8
    assert evaluate(invented, passages).score < 0.4


def test_reward_combines_signals_and_penalises_latency():
    assert compute_reward(RewardSignals(rating=1, critic_score=1.0)) > 0.95
    assert compute_reward(RewardSignals(rating=-1, critic_score=0.9)) < 0.3
    assert compute_reward(RewardSignals(rephrased=True)) == 0.0
    assert compute_reward(RewardSignals()) == 0.5
    slow = compute_reward(RewardSignals(rating=1, latency_ms=30_000))
    assert slow < compute_reward(RewardSignals(rating=1))


def test_preference_pairs_need_similar_queries_and_reward_gap():
    turns = [
        LoggedTurn(1, "how to apply for OHIP card", "good", 0.9, "en"),
        LoggedTurn(2, "how to apply for OHIP health card", "bad", 0.2, "en"),
        LoggedTurn(3, "best credit card for newcomers", "meh", 0.1, "en"),
    ]
    pairs = list(preference_pairs(turns))
    assert len(pairs) == 1
    assert pairs[0]["chosen"] == "good" and pairs[0]["rejected"] == "bad"
