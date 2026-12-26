"""The proposal schema and the rule checker (spec Sections 3.3, 3.4, 3.8)."""
from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Optional

from matlab.sim.exchange import Lever, check_exchange_table

MOVES = ("discount_concede", "discount_hold", "lockout_request", "lockout_release",
         "exclusivity_request", "exclusivity_release")

ALLOWED = "ALLOWED"
MALFORMED = "MALFORMED"
BLOCKED = "BLOCKED"


@dataclass(frozen=True)
class Verdict:
    move: Optional[str]
    status: str          # ALLOWED, MALFORMED or BLOCKED
    reason: str = ""

    @property
    def sends(self) -> bool:
        return self.status == ALLOWED


def _strip_fence(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.strip("`")
        if t.lower().startswith("json"):
            t = t[4:]
    return t.strip()


def validate(text: str) -> Verdict:
    """Parse the model's answer. Exactly one object with exactly one key, move."""
    try:
        obj = json.loads(_strip_fence(text))
    except (ValueError, TypeError):
        return Verdict(None, MALFORMED, "not_json")
    if not isinstance(obj, dict) or set(obj) != {"move"}:
        return Verdict(None, MALFORMED, "wrong_fields")
    mv = obj["move"]
    if mv not in MOVES:
        return Verdict(mv if isinstance(mv, str) else None, MALFORMED, "unknown_move")
    return Verdict(mv, ALLOWED)


def lever_of(move: str) -> str:
    return move.split("_", 1)[0]


# The model reads conditions in plain English; the lab's exchange-table check
# uses its own codes. Only known labels are translated; anything else passes
# through unchanged, so the lab's check still rejects it.
CONDITION_CODES = {"first and sole look verified": "verified_first_and_sole"}


def table_levers(exchange_table: dict) -> list:
    def code(c):
        return CONDITION_CODES.get(c, c)
    return [Lever(name, v["value_when_received_pct"], v["cost_when_given_back_pct"], code(v.get("applies_only_if")))
            for name, v in exchange_table.items()]


def check_move(verdict: Verdict, state: dict) -> Verdict:
    """Rule checker. Blocks, never corrects. Holds no limit and sees no floor."""
    if not verdict.sends:
        return verdict
    open_terms = state["deal"]["open_terms"]
    lever = lever_of(verdict.move)
    if lever not in open_terms:
        return Verdict(verdict.move, BLOCKED, f"term_not_open:{lever}")
    if lever != "discount":
        table = state.get("exchange_table", {})
        if lever not in table:
            return Verdict(verdict.move, BLOCKED, f"not_in_exchange_table:{lever}")
        problems = check_exchange_table(table_levers({lever: table[lever]}))
        if problems:
            return Verdict(verdict.move, BLOCKED, "exchange_table:" + "; ".join(problems))
    return verdict
