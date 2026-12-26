"""Tailoring presets: what a run knows, how a preset is chosen, and what off-policy evaluation makes of the logs."""

import json

import numpy as np
import pytest

from agent_runtime.career.evals.golden import GOLDEN
from agent_runtime.career.evals.run import Options, run_case
from agent_runtime.career.pipeline import STAGES
from agent_runtime.career.presets import FEATURES, PRESETS, SPACE, features
from agent_runtime.career.schemas import FitVerdict, GapAnalysis, Intake, JDAnalysis
from agent_runtime.harness import Budget, MemoryStore, RunContext, execute
from agent_runtime.llm import OfflineLLM
from agent_runtime.ope import LoggedStep, evaluate_policy, greedy
from agent_runtime.policy import LinearThompsonSampling, Uniform, build_policy

OFFLINE = OfflineLLM()


def known(case):
    store = MemoryStore()
    inputs = {"resume_text": case.resume, "jd_text": case.jd, "jd_source": "pasted", "continue_if_far": True}
    execute(RunContext(store=store, llm_for=lambda p: OFFLINE, budget=Budget(), lang=case.lang, inputs=inputs), STAGES)
    a = store.artifacts
    return (
        Intake.model_validate(a["intake"]),
        JDAnalysis.model_validate(a["analyze_jd"]),
        GapAnalysis.model_validate(a["gap"]),
        FitVerdict.model_validate(a["fit"]),
    )


@pytest.mark.parametrize("case", GOLDEN[:3] + GOLDEN[-3:], ids=lambda c: c.name)
def test_features_are_numbers_between_zero_and_one(case):
    x = features(*known(case), lang=case.lang, facts=2)
    assert x.shape == (len(FEATURES),) and x.min() >= 0 and x.max() <= 1 and x[0] == 1
    by_name = dict(zip(FEATURES, x, strict=True))
    assert sum(v for k, v in by_name.items() if k.startswith("family_")) == 1
    assert by_name["zh"] == (case.lang == "zh")


@pytest.mark.parametrize("name", PRESETS)
def test_every_preset_finishes_and_keeps_its_word(name):
    case = next(c for c in GOLDEN if c.name == "flask-to-backend")
    preset = PRESETS[name]
    ran = run_case(case, Options(llm_for=lambda p: OFFLINE, tailoring=True, preset=preset.inputs()))
    assert ran.tailoring.status == "succeeded" and ran.tailoring.rounds <= preset.loops + 1
    assert all(ran.tailoring.checks[k] for k in ("no_gap_skills", "lines_intact", "reads_back", "answers_used"))


# -- the policies ------------------------------------------------------------------------------------------
def test_uniform_picks_every_preset_and_logs_the_true_probability():
    policy, rng, x = build_policy("uniform", space=SPACE), np.random.default_rng(1), np.ones(SPACE.dim)
    picks = [policy.select(x, rng) for _ in range(400)]
    assert {d.arm for d in picks} == set(PRESETS) and {d.propensity for d in picks} == {1 / len(PRESETS)}


def test_statistics_gathered_by_one_policy_serve_another():
    x, seen = np.ones(SPACE.dim) / 2, Uniform(space=SPACE)
    for _ in range(60):
        seen.update(x, "focused", 0.9)
        for other in ("standard", "single", "focused_single"):
            seen.update(x, other, 0.2)
    state = json.loads(json.dumps(seen.to_state()))
    learned = build_policy("linear_ts", {**state, "name": "linear_ts", "params": {}}, SPACE)
    assert isinstance(learned, LinearThompsonSampling) and learned.version == seen.version
    assert learned.action_probs(x)["focused"] > 0.9


def test_a_state_with_other_features_is_not_misread():
    state = Uniform(space=SPACE).to_state() | {"feature_names": ["something", "else"], "version": 9}
    assert build_policy("uniform", state, SPACE).version == 0


# -- off-policy evaluation -----------------------------------------------------------------------------------
def test_off_policy_estimates_are_unbiased_for_tailoring_logs():
    """200 logs of 300 runs each: one estimate may be off, their mean must hit the true value."""
    rng = np.random.default_rng(5)
    theta = {a: rng.uniform(0, 0.25, SPACE.dim) for a in SPACE.arms}

    def mean(x, a):
        return float(np.clip(theta[a] @ x, 0, 1))

    def draw():
        x = np.zeros(SPACE.dim)
        x[0], x[1 + rng.integers(5)] = 1.0, 1.0
        x[6:] = rng.random(SPACE.dim - 6) * (rng.random(SPACE.dim - 6) < 0.4)
        return x

    contexts = [draw() for _ in range(400)]  # a fixed population, so the true value is exact
    target = greedy(lambda x: {a: mean(x, a) for a in SPACE.arms})
    truth = np.mean([max(mean(x, a) for a in SPACE.arms) for x in contexts])
    # The behaviour policy favours two presets, as a learning policy would
    probs = {a: p for a, p in zip(SPACE.arms, (0.4, 0.1, 0.35, 0.15), strict=True)}
    estimates = []
    for _ in range(200):
        logs = []
        for i in rng.integers(0, len(contexts), 300):
            arm = str(rng.choice(SPACE.arms, p=list(probs.values())))
            logs.append(LoggedStep(contexts[i], arm, probs[arm], float(rng.random() < mean(contexts[i], arm))))
        est = evaluate_policy(logs, target, arms=SPACE.arms, bootstrap=1)
        estimates.append((est.ips, est.snips, est.dr))
    ips, snips, dr = np.mean(estimates, axis=0)
    spread = np.std(estimates, axis=0) / np.sqrt(len(estimates))
    assert abs(ips - truth) < 3 * spread[0]  # IPS is exactly unbiased
    assert abs(snips - truth) < 0.02 and abs(dr - truth) < 0.02  # these trade a little bias for less variance
    assert np.std([e[2] for e in estimates]) < np.std([e[0] for e in estimates])


def test_thompson_samples_the_distribution_written_to_the_log(monkeypatch):
    policy = LinearThompsonSampling(space=SPACE)
    rng = np.random.default_rng(93)

    # Force a posterior so confident every Monte Carlo sample favours one arm.
    def scores(x, n, rng):
        return np.tile([1.0, 0.0, 0.0, 0.0], (n, 1))

    monkeypatch.setattr(policy, "_sample_scores", scores)
    decisions = [policy.select(np.ones(SPACE.dim), rng) for _ in range(800)]
    assert {d.arm for d in decisions} == set(SPACE.arms)
    assert all(d.propensity == d.probs[d.arm] and min(d.probs.values()) >= 0.01 for d in decisions)
