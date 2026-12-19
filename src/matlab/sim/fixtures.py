"""Demo fixtures shared by tests, experiments and the README demo.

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
from matlab.sim.exchange import *  # noqa: F401,F403


def build_demo(clock: Optional[Clock] = None, **rule_overrides):
    """Builds a gate populated with the illustrative Harrow Lane and Ellery
    Bay data. Returns (gate, channel, router, history, audit, private_key)."""
    clock = clock or FakeClock()
    key = Ed25519PrivateKey.generate()
    payload, sig = sign_rules(RuleSet(version="eq-block-v4.1", **rule_overrides), key)
    elig = EligibilityStore()
    elig.add(EligibilityRecord("CPL-LEI", "CPL-PARENT", True, True, True, 150_000_000))
    elig.add(EligibilityRecord("CPL-AFF-LEI", "CPL-PARENT", True, True, True, 150_000_000))
    elig.add(EligibilityRecord("STN-LEI", "STN-PARENT", True, True, True, 200_000_000))
    elig.add(EligibilityRecord("BAD-LEI", "BAD-PARENT", False, True, True, 0))
    market = MarketData()
    market.prices["XYZ"] = 40.00
    market.impact["XYZ"] = (1_800_000, 0.024)
    funds = {"ELLERY": FundRecord(250_000_000, 400_000_000, 25.0, 0.0, 10, "2033-12-31")}
    history, audit = HistoryStore(), AuditLog()
    gate = Gate(payload, sig, key.public_key(), elig, market, BlockCostModel(), funds,
                NavStressModel(), history, audit, clock)
    router = OutboundRouter(audit, clock)
    channel = NegotiationChannel(gate, router, InboundFilter(history, audit), clock)
    return gate, channel, router, history, audit, key


def block_proposal(nid: str, discount: float = 2.45, shares: int = 1_800_000, lockout: int = 5,
                   exclusive: bool = True, action: str = "OFFER", settlement: str = "T+1") -> dict:
    return {"negotiation_id": nid, "round": 1, "action": action, "final": False, "shares": shares,
            "discount_pct": discount, "lockout_days": lockout, "exclusive": exclusive,
            "settlement": settlement}
