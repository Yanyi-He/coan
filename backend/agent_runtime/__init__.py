"""COAN settlement assistant runtime.

Framework-free on purpose: everything here is plain Python + NumPy so the
policy, retrieval, critic and off-policy evaluation can be unit-tested and
benchmarked without Django or a network connection. The Django app
(`apps.agent`) wires in persistence, tools backed by the database and HTTP
streaming.
"""

from .agent import SettlementAgent
from .policy import ARMS, EpsilonGreedy, LinearThompsonSampling, LinUCB, build_policy

__all__ = ["ARMS", "EpsilonGreedy", "LinUCB", "LinearThompsonSampling", "SettlementAgent", "build_policy"]
