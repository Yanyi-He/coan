# ADR 0003 — Strategy selection as a contextual bandit

**Status:** accepted

## Context
The settlement assistant can answer directly, retrieve, decompose a question into sub-queries, or ask a clarifying question. No single strategy is best: retrieval adds latency for small talk, decomposition is wasteful for "How do I get a SIN?", and clarifying questions annoy users who gave enough detail.

## Decision
Treat the strategy choice as a contextual bandit:
- Context: a 16-dim, human-readable feature vector (intent lexicon hits, language, length, multi-question, turn index, profile completeness).
- Policy: Linear Thompson Sampling, one Bayesian linear regression per arm, with propensities estimated by posterior sampling and clipped at 0.01.
- Reward: weighted mix of explicit feedback, an automatic groundedness critic, implicit signals, and a cost penalty, normalised to [0, 1].
- Logged `(x, a, p, r)` tuples enable IPS / SNIPS / Doubly-Robust off-policy evaluation of candidate policies before rollout.

We chose a bandit over full-episode RL because each turn's strategy choice has a short, attributable outcome; the sequence-level problem (multi-turn planning) is handled by the agent loop itself.

## Consequences
+ Learns online from a few hundred interactions; interpretable per-arm weights.
+ Every logged trajectory doubles as training data for DPO / reward models.
− Requires propensity logging discipline; changing feature definitions bumps `policy_version` and resets posteriors.
