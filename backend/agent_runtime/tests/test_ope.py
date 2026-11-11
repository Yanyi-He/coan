import numpy as np

from agent_runtime.features import DIM
from agent_runtime.ope import LoggedStep, evaluate_policy, greedy
from agent_runtime.policy import ARMS


def test_ips_and_dr_recover_target_policy_value():
    rng = np.random.default_rng(11)
    theta = {a: rng.normal(0.2, 0.2, DIM) for a in ARMS}

    def mean(x, a):
        return float(np.clip(theta[a] @ x / 3, 0, 1))

    def ctx():
        x = (rng.random(DIM) < 0.3).astype(float)
        x[0] = 1.0
        return x

    logs = []
    for _ in range(6000):  # behaviour policy: uniform random, propensity 1/K
        x = ctx()
        a = ARMS[rng.integers(len(ARMS))]
        logs.append(LoggedStep(x, a, 1 / len(ARMS), float(rng.random() < mean(x, a))))

    target = greedy(lambda x: {a: mean(x, a) for a in ARMS})
    truth = np.mean([max(mean(x, a) for a in ARMS) for x in (ctx() for _ in range(20000))])
    est = evaluate_policy(logs, target, arms=ARMS, bootstrap=200)
    assert abs(est.ips - truth) < 0.05
    assert abs(est.snips - truth) < 0.05
    assert abs(est.dr - truth) < 0.04
    assert est.dr_ci95[0] < est.dr < est.dr_ci95[1]
    assert 0 < est.effective_sample_size <= len(logs)
