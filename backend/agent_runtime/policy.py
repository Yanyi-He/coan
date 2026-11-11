"""Contextual-bandit policies for choosing the answering strategy (arm).

All policies expose:
  * ``select(x, rng) -> Decision`` — chosen arm plus the logging propensity
  * ``action_probs(x) -> dict``     — the policy's action distribution (for OPE)
  * ``update(x, arm, reward)``      — online posterior / ridge update
  * ``to_state()`` / ``from_state()`` — JSON-serialisable persistence
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, ClassVar

import numpy as np

from .features import DIM, FEATURE_NAMES

ARMS: tuple[str, ...] = ("direct", "clarify", "rag", "rag_tools", "decompose")
MIN_PROPENSITY = 0.01


def _prior(**weights: float) -> np.ndarray:
    vec = np.zeros(DIM)
    index = {name: i for i, name in enumerate(FEATURE_NAMES)}
    for name, value in weights.items():
        if name == "intents":
            for i, fname in enumerate(FEATURE_NAMES):
                if fname.startswith("intent_"):
                    vec[i] += value
        else:
            vec[index[name]] = value
    return vec


# Cold-start beliefs: sensible defaults the data can overturn (prior strength = `prior_precision`).
PRIOR_MEANS: dict[str, np.ndarray] = {
    "direct": _prior(bias=0.35, smalltalk=0.5, intents=-0.10),
    "clarify": _prior(bias=0.30, length=-0.30, smalltalk=-0.30, has_location=-0.05),
    "rag": _prior(bias=0.55, intents=0.10, smalltalk=-0.40),
    "rag_tools": _prior(
        bias=0.50,
        intent_employment=0.15,
        intent_housing=0.10,
        intent_daily_life=0.15,
        intent_education=0.05,
        smalltalk=-0.40,
    ),
    "decompose": _prior(bias=0.45, multi_question=0.25, length=0.15, smalltalk=-0.40),
}


@dataclass(frozen=True)
class Decision:
    arm: str
    propensity: float
    probs: dict[str, float]
    expected: dict[str, float]


class _RidgeArm:
    """Bayesian linear regression sufficient statistics for one arm."""

    def __init__(self, dim: int, prior_precision: float, prior_mean: np.ndarray) -> None:
        self.A = prior_precision * np.eye(dim)
        self.b = prior_precision * prior_mean.astype(float)
        self._refresh()

    def _refresh(self) -> None:
        self.A_inv = np.linalg.inv(self.A)
        self.mean = self.A_inv @ self.b

    def update(self, x: np.ndarray, reward: float) -> None:
        self.A += np.outer(x, x)
        self.b += reward * x
        self._refresh()

    def state(self) -> dict[str, Any]:
        return {"A": self.A.tolist(), "b": self.b.tolist()}

    @classmethod
    def from_state(cls, data: dict[str, Any]) -> _RidgeArm:
        arm = cls.__new__(cls)
        arm.A = np.asarray(data["A"], dtype=float)
        arm.b = np.asarray(data["b"], dtype=float)
        arm._refresh()
        return arm


class _BasePolicy:
    name: ClassVar[str] = "base"

    def __init__(
        self,
        *,
        arms: tuple[str, ...] = ARMS,
        prior_precision: float = 2.0,
        version: int = 0,
        n_updates: int = 0,
        **params: Any,
    ) -> None:
        self.arms_order = arms
        self.prior_precision = prior_precision
        self.arms = {a: _RidgeArm(DIM, prior_precision, PRIOR_MEANS.get(a, np.zeros(DIM))) for a in arms}
        self.version = version
        self.n_updates = n_updates
        self.params = params

    # -- learning ----------------------------------------------------------
    def update(self, x: np.ndarray, arm: str, reward: float) -> None:
        self.arms[arm].update(np.asarray(x, dtype=float), float(np.clip(reward, 0.0, 1.0)))
        self.n_updates += 1
        self.version += 1

    def revise(self, x: np.ndarray, arm: str, old_reward: float, new_reward: float) -> None:
        """Replace a previously applied reward (e.g. a late thumbs-down).

        For ridge/Bayesian linear regression this is exact: A already contains
        xxᵀ, so only b changes by (new − old)·x.
        """
        delta = float(np.clip(new_reward, 0, 1) - np.clip(old_reward, 0, 1))
        if delta:
            ridge = self.arms[arm]
            ridge.b += delta * np.asarray(x, dtype=float)
            ridge._refresh()
            self.version += 1

    def expected_rewards(self, x: np.ndarray) -> dict[str, float]:
        return {a: float(self.arms[a].mean @ x) for a in self.arms_order}

    # -- persistence -------------------------------------------------------
    def to_state(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "version": self.version,
            "n_updates": self.n_updates,
            "prior_precision": self.prior_precision,
            "params": self.params,
            "feature_names": list(FEATURE_NAMES),
            "arms": {a: self.arms[a].state() for a in self.arms_order},
        }

    @classmethod
    def from_state(cls, state: dict[str, Any]) -> _BasePolicy:
        if state.get("feature_names") != list(FEATURE_NAMES):
            # Feature definitions changed: start a fresh posterior rather than misread old statistics.
            return cls(**state.get("params", {}))
        policy = cls(
            prior_precision=state["prior_precision"],
            version=state["version"],
            n_updates=state["n_updates"],
            **state.get("params", {}),
        )
        for arm, data in state["arms"].items():
            if arm in policy.arms:
                policy.arms[arm] = _RidgeArm.from_state(data)
        return policy

    # -- acting ------------------------------------------------------------
    def action_probs(self, x: np.ndarray) -> dict[str, float]:
        raise NotImplementedError

    def select(self, x: np.ndarray, rng: np.random.Generator | None = None) -> Decision:
        raise NotImplementedError


class LinearThompsonSampling(_BasePolicy):
    """Linear Thompson Sampling (Agrawal & Goyal, 2013).

    θ_a ~ N(μ_a, v² A_a⁻¹); play argmax_a θ_aᵀx. The logging propensity
    P(a | x) has no closed form, so it is estimated by Monte-Carlo sampling
    from the same posterior and clipped below at MIN_PROPENSITY.
    """

    name = "linear_ts"

    def __init__(self, *, v: float = 0.25, mc_samples: int = 256, **kwargs: Any) -> None:
        super().__init__(v=v, mc_samples=mc_samples, **kwargs)
        self.v, self.mc_samples = v, mc_samples

    def _sample_scores(self, x: np.ndarray, n: int, rng: np.random.Generator) -> np.ndarray:
        cols = []
        for a in self.arms_order:
            arm = self.arms[a]
            mean = float(arm.mean @ x)
            std = self.v * float(np.sqrt(max(x @ arm.A_inv @ x, 1e-12)))
            cols.append(rng.normal(mean, std, size=n))  # θᵀx is Gaussian: sample the projection directly
        return np.stack(cols, axis=1)

    def action_probs(self, x: np.ndarray, rng: np.random.Generator | None = None) -> dict[str, float]:
        rng = rng or np.random.default_rng(0)
        draws = self._sample_scores(np.asarray(x, dtype=float), self.mc_samples, rng)
        counts = np.bincount(np.argmax(draws, axis=1), minlength=len(self.arms_order)).astype(float)
        probs = np.maximum(counts / counts.sum(), MIN_PROPENSITY)
        probs /= probs.sum()
        return {a: float(p) for a, p in zip(self.arms_order, probs, strict=True)}

    def select(self, x: np.ndarray, rng: np.random.Generator | None = None) -> Decision:
        rng = rng or np.random.default_rng()
        x = np.asarray(x, dtype=float)
        choice = self.arms_order[int(np.argmax(self._sample_scores(x, 1, rng)[0]))]
        probs = self.action_probs(x, rng)
        return Decision(choice, probs[choice], probs, self.expected_rewards(x))


class LinUCB(_BasePolicy):
    """Disjoint LinUCB (Li et al., 2010) with ε-mixing so every arm keeps a logging propensity > 0."""

    name = "linucb"

    def __init__(self, *, alpha: float = 0.6, epsilon: float = 0.05, **kwargs: Any) -> None:
        super().__init__(alpha=alpha, epsilon=epsilon, **kwargs)
        self.alpha, self.epsilon = alpha, epsilon

    def _ucb(self, x: np.ndarray) -> dict[str, float]:
        return {
            a: float(self.arms[a].mean @ x + self.alpha * np.sqrt(max(x @ self.arms[a].A_inv @ x, 0.0)))
            for a in self.arms_order
        }

    def action_probs(self, x: np.ndarray) -> dict[str, float]:
        ucb = self._ucb(np.asarray(x, dtype=float))
        best = max(ucb, key=ucb.get)  # type: ignore[arg-type]
        k = len(self.arms_order)
        return {a: (1 - self.epsilon) * (a == best) + self.epsilon / k for a in self.arms_order}

    def select(self, x: np.ndarray, rng: np.random.Generator | None = None) -> Decision:
        rng = rng or np.random.default_rng()
        probs = self.action_probs(x)
        arm = str(rng.choice(self.arms_order, p=[probs[a] for a in self.arms_order]))
        return Decision(arm, probs[arm], probs, self.expected_rewards(np.asarray(x, dtype=float)))


class EpsilonGreedy(_BasePolicy):
    """Baseline: greedy on the ridge estimate, uniform exploration with probability ε."""

    name = "epsilon_greedy"

    def __init__(self, *, epsilon: float = 0.1, **kwargs: Any) -> None:
        super().__init__(epsilon=epsilon, **kwargs)
        self.epsilon = epsilon

    def action_probs(self, x: np.ndarray) -> dict[str, float]:
        exp = self.expected_rewards(np.asarray(x, dtype=float))
        best = max(exp, key=exp.get)  # type: ignore[arg-type]
        k = len(self.arms_order)
        return {a: (1 - self.epsilon) * (a == best) + self.epsilon / k for a in self.arms_order}

    def select(self, x: np.ndarray, rng: np.random.Generator | None = None) -> Decision:
        rng = rng or np.random.default_rng()
        probs = self.action_probs(x)
        arm = str(rng.choice(self.arms_order, p=[probs[a] for a in self.arms_order]))
        return Decision(arm, probs[arm], probs, self.expected_rewards(np.asarray(x, dtype=float)))


POLICIES: dict[str, type[_BasePolicy]] = {
    LinearThompsonSampling.name: LinearThompsonSampling,
    LinUCB.name: LinUCB,
    EpsilonGreedy.name: EpsilonGreedy,
}


def build_policy(name: str, state: dict[str, Any] | None = None) -> _BasePolicy:
    cls = POLICIES[name]
    if state and state.get("name") == name:
        return cls.from_state(state)
    return cls()
