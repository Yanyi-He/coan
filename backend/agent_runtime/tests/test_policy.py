import numpy as np
import pytest

from agent_runtime.features import DIM, featurize
from agent_runtime.policy import (
    ARMS,
    MIN_PROPENSITY,
    EpsilonGreedy,
    LinearThompsonSampling,
    LinUCB,
    build_policy,
)
from agent_runtime.types import UserContext


def make_env(seed=0):
    rng = np.random.default_rng(seed)
    theta = {a: rng.normal(0, 0.25, DIM) for a in ARMS}
    theta["rag"][0] = 0.55  # a reasonable default arm, like reality

    def context():
        x = np.zeros(DIM)
        x[0] = 1.0
        x[1:] = rng.random(DIM - 1) < 0.25
        return x

    def mean_reward(x, arm):
        return float(np.clip(theta[arm] @ x, 0.0, 1.0))

    return rng, context, mean_reward


@pytest.mark.parametrize("cls", [LinearThompsonSampling, LinUCB, EpsilonGreedy])
def test_policy_learns_to_beat_uniform(cls):
    rng, context, mean_reward = make_env(seed=3)
    policy = cls()
    regrets = []
    for _ in range(1500):
        x = context()
        d = policy.select(x, rng)
        best = max(mean_reward(x, a) for a in ARMS)
        reward = float(rng.random() < mean_reward(x, d.arm))
        policy.update(x, d.arm, reward)
        regrets.append(best - mean_reward(x, d.arm))
    early, late = np.mean(regrets[:300]), np.mean(regrets[-300:])
    assert late < early
    uniform = np.mean(
        [
            max(mean_reward(x, a) for a in ARMS) - np.mean([mean_reward(x, a) for a in ARMS])
            for x in (context() for _ in range(500))
        ]
    )
    assert late < 0.6 * uniform


def test_thompson_propensities_are_valid_and_logged(rng):
    policy = LinearThompsonSampling()
    x = featurize("How do I apply for OHIP and also open a bank account?", [], UserContext(lang="en"))
    d = policy.select(x, rng)
    assert d.arm in ARMS
    assert abs(sum(d.probs.values()) - 1) < 1e-9
    assert min(d.probs.values()) >= MIN_PROPENSITY - 1e-12
    assert d.propensity == d.probs[d.arm]


def test_cold_start_priors_route_smalltalk_and_multi_questions(rng):
    policy = LinearThompsonSampling()
    hello = policy.action_probs(featurize("你好，谢谢", [], UserContext()), rng)
    assert max(hello, key=hello.get) == "direct"
    multi = policy.expected_rewards(
        featurize(
            "I'm on a work permit in Toronto: how do I get OHIP, and also what's the best way to build credit?",
            [],
            UserContext(lang="en"),
        )
    )
    assert max(multi, key=multi.get) in {"decompose", "rag"}


def test_state_round_trip_preserves_posterior(rng):
    policy = LinearThompsonSampling()
    x = np.ones(DIM)
    for _ in range(10):
        policy.update(x, "rag", 1.0)
    restored = build_policy("linear_ts", policy.to_state())
    assert restored.version == policy.version == 10
    assert np.allclose(restored.arms["rag"].mean, policy.arms["rag"].mean)


def test_revise_matches_retraining_with_corrected_reward():
    x = np.linspace(0.1, 1.0, DIM)
    a = LinearThompsonSampling()
    a.update(x, "rag", 0.2)
    a.revise(x, "rag", 0.2, 0.9)
    b = LinearThompsonSampling()
    b.update(x, "rag", 0.9)
    assert np.allclose(a.arms["rag"].mean, b.arms["rag"].mean)
