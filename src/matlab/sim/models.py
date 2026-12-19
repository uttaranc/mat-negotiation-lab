"""Simulated market data, cost model, fund records and NAV stress model.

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


class MarketData:
    """Internal market data and the desk's calibrated impact model."""

    def __init__(self) -> None:
        self.prices: Dict[str, float] = {}
        self.impact: Dict[str, Tuple[float, float]] = {}   # security -> (reference shares, unwind pct)

    def reference_price(self, security: str) -> Optional[float]:
        return self.prices.get(security)

    def unwind_pct(self, security: str, shares: int) -> Optional[float]:
        cal = self.impact.get(security)
        if cal is None:
            return None
        ref_shares, ref_pct = cal
        return ref_pct * math.sqrt(shares / ref_shares)   # square-root impact approximation


@dataclass(frozen=True)
class BlockCostModel:
    carry_rate: float = 0.05
    hold_days: int = 3
    lockout_value_pct: float = 0.003
    lockout_days_for_credit: int = 5
    leakage_pct: float = 0.002


@dataclass
class FundRecord:
    pledged_pool_value_usd: float
    total_nav_usd: float
    leverage_limit_pct: float
    existing_borrowing_usd: float
    capital_call_notice_days: int
    fund_term_end: str           # ISO date


@dataclass(frozen=True)
class NavStressModel:
    """The fund's own stress model. Illustrative values."""
    headroom_curve: Tuple[Tuple[float, float], ...] = ((2.0, 0.15), (7.0, 0.02))
    forced_sale_cost_usd: float = 950_000
    orderly_cure_cost_usd: float = 100_000

    def breach_probability(self, headroom_pts: float) -> float:
        pts = sorted(self.headroom_curve)
        if headroom_pts <= pts[0][0]:
            return pts[0][1]
        if headroom_pts >= pts[-1][0]:
            return pts[-1][1]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if x0 <= headroom_pts <= x1:
                return y0 + (y1 - y0) * (headroom_pts - x0) / (x1 - x0)
        return pts[0][1]

    def breach_cost(self, cure_days: int, notice_days: int) -> float:
        return self.orderly_cure_cost_usd if cure_days >= notice_days else self.forced_sale_cost_usd
