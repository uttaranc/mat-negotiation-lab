"""What a counterparty may receive (EC-02).

PASS, FAIL and ESCALATED are internal verdicts returned to our negotiator. A
counterparty receives an approved offer or acceptance (only through the
release check), the one standard holding message, or nothing. No outbound
field carries a verdict, reason, score, count, budget, tier or threshold.
"""
from __future__ import annotations

import json
from typing import Optional

from matlab.channel import OutboundRouter
from matlab.core import Token

HOLDING = dict(OutboundRouter.HOLDING)


def holding_bytes() -> bytes:
    return json.dumps(HOLDING, sort_keys=True, separators=(",", ":")).encode("utf-8")


def counterparty_message(verdict: Token, awaiting_approval: bool = False, suspended: bool = False) -> Optional[bytes]:
    if awaiting_approval or suspended or verdict is Token.ESCALATED:
        return holding_bytes()          # approval wait, escalation and suspension look the same
    if verdict is Token.FAIL:
        return None                     # nothing leaves the firm
    raise ValueError("PASS is not a message: offers and acceptances leave only through the release check")
