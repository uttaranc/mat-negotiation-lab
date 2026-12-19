"""Signed rule set: values, signing and verification (DEV-04 replaces the code defaults with the signed policy file).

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


@dataclass(frozen=True)
class RuleSet:
    version: str
    # Block trading desk
    min_score_pct_of_notional: float = 0.0025      # 0.25% of notional
    max_notional_usd: float = 100_000_000
    absolute_floor_discount_pct: float = 1.80
    standing_approval_max_usd: float = 10_000_000  # binding trades up to here: standing approval
    desk_approval_max_usd: float = 50_000_000      # above here: risk approval
    allowed_settlement: Tuple[str, ...] = ("T+1",)
    # NAV facility (fund finance)
    nav_min_score_usd: float = 0.0                  # must be no worse than the reference terms
    nav_min_cure_business_days: int = 10
    nav_min_trigger_headroom_pts: float = 7.0
    nav_approved_governing_law: Tuple[str, ...] = ("New York", "England and Wales")
    nav_reference_spread_bps: float = 650.0
    nav_reference_trigger_pct: float = 25.0
    nav_reference_cure_days: int = 10
    # Budgets and timing
    session_rejection_budget: int = 3
    counterparty_rejection_budget: int = 6
    counterparty_window_seconds: float = 30 * 24 * 3600
    gate_response_seconds: float = 0.25
    reply_window_seconds: float = 2.0
    negotiator_defect_alert: int = 5

    @staticmethod
    def from_json(payload: bytes) -> "RuleSet":
        raw = json.loads(payload.decode("utf-8"))
        clean = {k: tuple(v) if isinstance(v, list) else v for k, v in raw.items()}
        return RuleSet(**clean)


class RuleSignatureError(Exception):
    pass


def sign_rules(rules: RuleSet, private_key: Ed25519PrivateKey) -> Tuple[bytes, bytes]:
    """Run OFFLINE by the rule owners. The gate never holds the private key."""
    payload = canonical(asdict(rules))
    return payload, private_key.sign(payload)


def load_signed_rules(payload: bytes, signature: bytes, public_key: Ed25519PublicKey) -> RuleSet:
    try:
        public_key.verify(signature, payload)
    except InvalidSignature as exc:
        raise RuleSignatureError("rule set signature is not valid") from exc
    return RuleSet.from_json(payload)
