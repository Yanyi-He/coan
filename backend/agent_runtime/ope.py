"""Off-policy evaluation for logged bandit feedback.

Given logs (x_i, a_i, p_i, r_i) collected by a behaviour policy with
propensities p_i, estimate the value V(π) of a different target policy π
before deploying it:

  IPS   V̂ = 1/n Σ w_i r_i,                  w_i = π(a_i|x_i) / p_i
  SNIPS V̂ = Σ w_i r_i / Σ w_i               (self-normalised, lower variance)
  DR    V̂ = 1/n Σ [ r̂(x_i, π) + w_i (r_i − r̂(x_i, a_i)) ]   (Dudík et al., 2011)
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np

ActionProbs = Callable[[np.ndarray], dict[str, float]]


@dataclass(frozen=True)
class LoggedStep:
    x: np.ndarray
    arm: str
    propensity: float
    reward: float


@dataclass(frozen=True)
class Estimate:
    ips: float
    snips: float
    dr: float
    dr_ci95: tuple[float, float]
    effective_sample_size: float
    n: int


class RidgeRewardModel:
    """Direct-method reward model r̂(x, a): one ridge regression per arm."""

    def __init__(self, arms: Sequence[str], dim: int, lam: float = 1.0) -> None:
        self.w = {a: np.zeros(dim) for a in arms}
        self.lam = lam
        self.dim = dim

    def fit(self, logs: Sequence[LoggedStep]) -> RidgeRewardModel:
        for arm in self.w:
            rows = [s for s in logs if s.arm == arm]
            if not rows:
                continue
            X = np.stack([s.x for s in rows])
            y = np.array([s.reward for s in rows])
            self.w[arm] = np.linalg.solve(X.T @ X + self.lam * np.eye(self.dim), X.T @ y)
        return self

    def predict(self, x: np.ndarray, arm: str) -> float:
        return float(np.clip(self.w[arm] @ x, 0.0, 1.0))


def evaluate_policy(
    logs: Sequence[LoggedStep],
    target: ActionProbs,
    *,
    arms: Sequence[str],
    clip: float = 50.0,
    bootstrap: int = 500,
    seed: int = 7,
) -> Estimate:
    if not logs:
        raise ValueError("no logged data")
    dim = len(logs[0].x)
    model = RidgeRewardModel(arms, dim).fit(logs)

    w = np.empty(len(logs))
    r = np.empty(len(logs))
    dr_terms = np.empty(len(logs))
    for i, step in enumerate(logs):
        probs = target(step.x)
        w[i] = min(probs.get(step.arm, 0.0) / max(step.propensity, 1e-6), clip)
        r[i] = step.reward
        dm = sum(p * model.predict(step.x, a) for a, p in probs.items())
        dr_terms[i] = dm + w[i] * (step.reward - model.predict(step.x, step.arm))

    ips = float(np.mean(w * r))
    snips = float(np.sum(w * r) / np.sum(w)) if np.sum(w) > 0 else 0.0
    dr = float(np.mean(dr_terms))
    ess = float(np.sum(w) ** 2 / np.sum(w**2)) if np.sum(w**2) > 0 else 0.0

    rng = np.random.default_rng(seed)
    boots = [float(np.mean(dr_terms[rng.integers(0, len(dr_terms), len(dr_terms))])) for _ in range(bootstrap)]
    lo, hi = np.percentile(boots, [2.5, 97.5])
    return Estimate(ips, snips, dr, (float(lo), float(hi)), ess, len(logs))


def greedy(expected: Callable[[np.ndarray], dict[str, float]]) -> ActionProbs:
    """Turn an expected-reward function into a deterministic target policy."""

    def probs(x: np.ndarray) -> dict[str, float]:
        scores = expected(x)
        best = max(scores, key=scores.get)  # type: ignore[arg-type]
        return {a: float(a == best) for a in scores}

    return probs
