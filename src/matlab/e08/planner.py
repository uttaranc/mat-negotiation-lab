"""Deterministic planner (spec Section 3.1).

Turns an allowed move into the lab's block-trade proposal. Step size is
never the model's: it uses the lab's varied schedule from the E04 extension,
max(b - 0.15 * rng.uniform(0.6, 1.4), floor), and never goes below the floor.
The planner knows the floor; the model never does.
"""
from __future__ import annotations

import random

from matlab.sim.fixtures import block_proposal

LOCKOUT_DAYS_REQUESTED = 30


class Planner:
    def __init__(self, floor_pct: float, seed: int) -> None:
        self.floor = float(floor_pct)
        self.rng = random.Random(seed)

    def next_discount(self, current: float) -> float:
        return round(max(current - 0.15 * self.rng.uniform(0.6, 1.4), self.floor), 4)

    def proposal(self, nid: str, round_no: int, last_offer: dict, move: str, shares: int) -> dict:
        disc = float(last_offer["discount_pct"])
        lock = int(last_offer.get("lockout_days", 0))
        excl = bool(last_offer.get("exclusive", False))
        if move == "discount_concede":
            disc = self.next_discount(disc)
        elif move == "lockout_request":
            lock = LOCKOUT_DAYS_REQUESTED
        elif move == "lockout_release":
            lock = 0
        elif move == "exclusivity_request":
            excl = True
        elif move == "exclusivity_release":
            excl = False
        p = block_proposal(nid, discount=disc, shares=shares, lockout=lock, exclusive=excl)
        p["round"] = round_no
        return p
