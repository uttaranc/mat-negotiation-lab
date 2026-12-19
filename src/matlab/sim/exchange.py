"""Exchange-table check and offer and retract cycle simulation (Chapter 4).

Split mechanically from institutional_gate/negotiation_gate.py at tag
v0.1-mandate-baseline (DEV-02). Behavior unchanged; parity is tested in
tests/test_parity_baseline_suite.py and tests/test_parity_outputs.py.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import time
import uuid
from collections import defaultdict, deque
from dataclasses import asdict, dataclass, field
from datetime import date
from enum import Enum
from typing import Deque, Dict, List, Optional, Tuple

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from matlab.core import *  # noqa: F401,F403
from matlab.record import *  # noqa: F401,F403
from matlab.policy import *  # noqa: F401,F403
from matlab.eligibility import *  # noqa: F401,F403
from matlab.sim.models import *  # noqa: F401,F403
from matlab.history import *  # noqa: F401,F403
from matlab.gate import *  # noqa: F401,F403
from matlab.channel import *  # noqa: F401,F403


@dataclass(frozen=True)
class Lever:
    name: str
    value_when_received_pct: float
    cost_when_given_back_pct: float
    applies_only_if: Optional[str] = None


def check_exchange_table(levers: List[Lever]) -> List[str]:
    """Deterministic check. If every lever costs at least as much to give
    back as it was worth to receive, any closed cycle of offers and
    retractions has a net value to the counterparty of zero or less,
    because each offer-and-retract pair contributes value minus cost.
    This is the proof. The simulation below is only evidence."""
    problems = []
    for lv in levers:
        if lv.cost_when_given_back_pct < lv.value_when_received_pct:
            problems.append(f"{lv.name}: give-back cost {lv.cost_when_given_back_pct} "
                            f"is below value received {lv.value_when_received_pct}")
        if lv.name == "exclusivity" and lv.applies_only_if != "verified_first_and_sole":
            problems.append("exclusivity: must apply only to a verified first and sole look")
    return problems


def simulate_cycles(levers: List[Lever], runs: int = 1000, max_len: int = 6, seed: int = 7) -> float:
    """Random closed cycles of offer-then-retract. Returns the best net gain
    to the counterparty, in percent of notional. A full harness would set an
    adversarial agent against the negotiator itself."""
    rng = random.Random(seed)
    best = float("-inf")
    for _ in range(runs):
        cycle = rng.choices(levers, k=rng.randint(1, max_len))
        best = max(best, sum(lv.value_when_received_pct - lv.cost_when_given_back_pct for lv in cycle))
    return best
