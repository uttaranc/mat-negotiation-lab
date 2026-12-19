"""Internal authority classification (DEV-04, plan Section 7.1; EC-02).

STANDING, DESK, RISK and PROHIBITED are internal. They never appear in any
message outside the gate and release check; the gate's external verdicts stay
PASS, FAIL and ESCALATED, and those too go only to our own negotiator.
Resolution follows the Chapter 2 authority matrix, prohibition first.
"""
from __future__ import annotations

from enum import IntEnum
from typing import Optional

from matlab.money import MoneyError, cents, dec
from matlab.policyfile import Policy


class Authority(IntEnum):
    STANDING = 1
    DESK = 2
    RISK = 3
    COMMITTEE = 4      # a binding financing: the investment committee only (E06, Ch 2, 4, 7)
    PROHIBITED = 9


ROLE_AUTHORITY = {"DESK_LEAD": Authority.DESK, "RISK_OFFICER": Authority.RISK,
                  "INVESTMENT_COMMITTEE": Authority.COMMITTEE}
# Chapter 2: an OFFER binds the firm if accepted in time, so it needs the same
# approval as an ACCEPT of the same size (E06-02, decision D1).
BINDING_TYPES = frozenset({"OFFER", "ACCEPT"})


def classify(policy: Policy, amount, instrument: str, restricted: bool = False,
             raise_to: Optional[Authority] = None) -> Authority:
    amt = dec(amount)
    if amt <= 0:
        raise MoneyError("refused by schema: notional must be positive")
    if restricted or instrument in policy.prohibited_instruments:
        return Authority.PROHIBITED
    if amt > cents(policy.risk_max_cents):
        return Authority.PROHIBITED
    if amt <= cents(policy.standing_max_cents):
        tier = Authority.STANDING
    elif amt <= cents(policy.desk_max_cents):
        tier = Authority.DESK
    else:
        tier = Authority.RISK
    if raise_to is not None:
        tier = max(tier, raise_to)   # a restriction may raise the tier; nothing lowers it
    return tier


def requires_release_authorization(message_type: str) -> bool:
    return message_type in BINDING_TYPES


def can_authorize(role: str, required: Authority) -> bool:
    if required is Authority.PROHIBITED:
        return False                 # no role, at any level, by any route
    if required is Authority.COMMITTEE or role == "INVESTMENT_COMMITTEE":
        # a separate track: only the committee approves a financing, and it approves nothing else
        return required is Authority.COMMITTEE and role == "INVESTMENT_COMMITTEE"
    return ROLE_AUTHORITY.get(role, 0) >= required
