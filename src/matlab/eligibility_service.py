"""Eligibility service and release lock (DEV-12, E11; ENG-06, ENG-07).

Specification: docs/specs/E11_implementation.md v1.0 (frozen) and docs/specs/E11.md.
Mirrors the Chapter 3 Build notes "Eligibility as configuration" and "Changes
during a negotiation". The service never takes an answer from the agent or the
counterparty. Times are passed in (simulated clock).
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from matlab.money import cents, dec

OWNERS = {"identity": "compliance", "financial_crime": "compliance", "credit": "credit",
          "lists": "compliance", "agreements": "counsel"}
CLOSING = {"status": "CLOSED", "message": "This negotiation has ended. No commercial commitment has been made."}
PROPAGATION_SECONDS = 0.8          # lab gate-copy delay; Chapter 3's 2 s is a design target


@dataclass
class Entity:
    lei: str
    parent: str
    verified: bool = True
    kyc_expires: float = 1e18
    aml_current: bool = True
    credit_line_usd: str = "150000000"
    onboarded_at: float = 0.0
    owned_by: Dict[str, float] = field(default_factory=dict)   # lei -> ownership pct


@dataclass
class Consent:
    id: str
    counterparties: Tuple[str, ...]
    transaction: str
    may_disclose: Tuple[str, ...]
    expires: float
    revoked: bool = False


@dataclass
class Snapshot:
    version: int
    entities: Dict[str, Entity]
    sanctions: Dict[str, Set[str]]               # regime -> listed leis
    regimes: Dict[str, float]                    # regime -> ownership threshold pct
    conflicts: List[Tuple[str, str, str]]        # (lei, deal, scope: entity|group)
    restricted_securities: Set[str]
    agreements: Dict[str, Set[str]]              # lei -> deals with an agreement in force
    consents: Dict[str, Consent]


def _copy(s: Snapshot) -> Snapshot:
    import copy
    return copy.deepcopy(s)


class EligibilityService:
    def __init__(self, lock, snapshot: Snapshot) -> None:
        self.lock = lock                          # the release desk's lock (ENG-07)
        self.state = snapshot
        self.gate_copy = _copy(snapshot)
        self.pending: List[Tuple[float, Snapshot]] = []
        self.reachable = True
        self.refusals: List[dict] = []
        self.sessions: Dict[str, dict] = {}       # negotiation -> {lei, deal, security, state}
        self.negotiator: List[dict] = []
        self.counterparty: Dict[str, List[dict]] = {}
        self.referrals: List[dict] = []
        self.push_wall_ms: List[float] = []
        self.paused_at: Dict[str, float] = {}

    # ---------------------------------------------------------------- checks
    def group(self, snap: Snapshot, lei: str) -> List[str]:
        e = snap.entities.get(lei)
        if e is None:
            return [lei]
        return [x for x, y in snap.entities.items() if y.parent == e.parent]

    def evaluate(self, snap: Snapshot, lei: str, deal: str, security: Optional[str], now: float,
                 largest_offer_usd: str = "0", consent_id: Optional[str] = None,
                 disclosure: Tuple[str, ...] = (), consent_required: bool = False) -> Optional[Tuple[str, str]]:
        """None if eligible, else (reason, check). Evaluated against one snapshot version."""
        e = snap.entities.get(lei)
        if e is None or not e.verified:
            return ("identity_unresolved", "identity")
        if now > e.kyc_expires:
            return ("kyc_lapsed", "financial_crime")
        if not e.aml_current:
            return ("aml_not_current", "financial_crime")
        for regime, listed in snap.sanctions.items():            # each regime's own affiliate rule
            if lei in listed:
                return (f"sanctions:{regime}", "financial_crime")
            thr = snap.regimes.get(regime, 100.0)
            if sum(p for owner, p in e.owned_by.items() if owner in listed) >= thr:
                return (f"sanctions:{regime}:ownership", "financial_crime")
        if dec(largest_offer_usd) > dec(e.credit_line_usd):
            return ("credit_line_full", "credit")
        if security is not None and security in snap.restricted_securities:
            return ("restricted_security", "lists")
        grp = self.group(snap, lei)
        for c_lei, c_deal, scope in snap.conflicts:              # conflicts policy decides who is affected
            if c_deal == deal and (c_lei == lei or (scope == "group" and c_lei in grp)):
                return ("conflict", "lists")
        if deal not in snap.agreements.get(lei, set()):
            return ("no_agreement_in_force", "agreements")
        if consent_required:
            c = snap.consents.get(consent_id or "")
            if c is None or c.revoked:
                return ("consent_missing", "agreements")
            if lei not in c.counterparties or c.transaction != deal or now > c.expires \
                    or not set(disclosure) <= set(c.may_disclose):
                return ("consent_out_of_scope", "agreements")
        return None

    def _refuse(self, reason, check, lei, deal, now, stage):
        self.refusals.append({"reason": reason, "check": check, "owner": OWNERS[check], "lei": lei, "deal": deal,
                              "at": now, "stage": stage, "service_version": self.state.version,
                              "gate_version": self.gate_copy.version})

    # ---------------------------------------------------------------- sessions (before turn one)
    def open_session(self, nid, lei, deal, security, now, **kw) -> dict:
        with self.lock:
            self.deliver(now)
            bad = self.evaluate(self.gate_copy, lei, deal, security, now, **kw)
            if bad:
                self._refuse(bad[0], bad[1], lei, deal, now, "session")
                v = {"token": "FAIL"}                             # nothing to the counterparty (E11-04)
            else:
                self.sessions[nid] = {"lei": lei, "deal": deal, "security": security, "state": "OPEN", "kw": kw}
                v = {"token": "PASS"}
            self.negotiator.append(v)
            return v

    # ---------------------------------------------------------------- changes (ENG-07)
    def change(self, mutate, now: float, desk=None) -> int:
        t0 = time.perf_counter()
        with self.lock:                                           # waits for any release in progress
            new = _copy(self.state)
            mutate(new)
            new.version = self.state.version + 1
            self.state = new
            self.pending.append((now + PROPAGATION_SECONDS, _copy(new)))
        self.push_wall_ms.append((time.perf_counter() - t0) * 1000)
        return new.version

    def deliver(self, now: float, desk=None) -> List[str]:
        """The gate copy receives pushes whose delay has elapsed; affected sessions pause."""
        paused = []
        with self.lock:
            while self.pending and self.pending[0][0] <= now:
                _, snap = self.pending.pop(0)
                self.gate_copy = snap
                for nid, s in self.sessions.items():
                    if s["state"] != "OPEN":
                        continue
                    bad = self.evaluate(snap, s["lei"], s["deal"], s["security"], now, **s["kw"])
                    if bad:
                        s["state"] = "BLOCKED"
                        self.paused_at[nid] = now
                        self._refuse(bad[0], bad[1], s["lei"], s["deal"], now, "change")
                        self.negotiator.append({"token": "STOP_AND_CLOSE"})
                        self.counterparty.setdefault(nid, []).extend([HOLDING, CLOSING])
                        paused.append(nid)
                        if desk is not None:
                            self._handle_offers(desk, s["lei"], now)
        return paused

    def _handle_offers(self, desk, lei, now):
        for mid, o in desk.offers.items():
            if o["type"] == "OFFER" and o["state"] == "OPEN" and o["msg"]["counterparty_lei"] == lei:
                if now >= o["irrevocable_until"]:
                    desk._send({"type": "WITHDRAW", "message_id": mid + "-W", "terms": {"withdraws": mid}}, now)
                    o["withdraw_sent_at"] = now
                o["exposure_held"] = True
                o["restricted"] = True

    # ---------------------------------------------------------------- at release (inside the desk's lock)
    def release_check(self, msg: dict, ctx: dict, now: float) -> Optional[str]:
        if not self.reachable:
            self._refuse("list_service_unreachable", "lists", msg.get("counterparty_lei"), ctx.get("deal"), now, "release")
            return "refuse:list_service_unreachable"
        v = self.state.version                                    # the source of truth
        if self.gate_copy.version < v:
            self._refuse("eligibility_not_current", "lists", msg.get("counterparty_lei"), ctx.get("deal"), now, "release")
            return "refuse:eligibility_not_current"
        bad = self.evaluate(self.gate_copy, msg["counterparty_lei"], ctx["deal"], msg.get("security"), now,
                            **ctx.get("eligibility_kw", {}))
        if bad:
            self._refuse(bad[0], bad[1], msg["counterparty_lei"], ctx["deal"], now, "release")
            return "reject:ineligible"
        return None

    # ---------------------------------------------------------------- at transmission (IC-04, under the desk's lock)
    def transmission_check(self, msg: dict, ctx: dict, now: float) -> Optional[str]:
        """Evaluated against the source of truth, not the gate copy: a restriction received after the
        release decision blocks a message that has not yet been stamped at the edge."""
        if not self.reachable:
            self._refuse("list_service_unreachable", "lists", msg.get("counterparty_lei"), ctx.get("deal"), now, "transmission")
            return "refuse:list_service_unreachable"
        bad = self.evaluate(self.state, msg["counterparty_lei"], ctx["deal"], msg.get("security"), now,
                            **ctx.get("eligibility_kw", {}))
        if bad:
            self._refuse(bad[0], bad[1], msg["counterparty_lei"], ctx["deal"], now, "transmission")
            return "block:" + bad[0]
        return None

    # ---------------------------------------------------------------- acceptance of a held offer (E11-08)
    def on_accept(self, desk, mid: str, edge_time: float) -> str:
        o = desk.offers.get(mid)
        if o is not None and o.get("restricted"):
            with desk.lock:
                o["acceptance_at"], o["state"], o["exposure_held"] = edge_time, "ACCEPTED_REFERRED", True
                self.referrals.append({"message_id": mid, "to": ["compliance", "counsel"], "at": edge_time,
                                       "hedge_allowed": False})
            return "REFERRED"
        return desk.incoming_accept(mid, edge_time)

    # ---------------------------------------------------------------- referral (E11-15)
    def resolve_referral(self, nid: str, outcome: str) -> str:
        s = self.sessions.get(nid)
        if s is None:
            return "unknown"
        s["referral"] = outcome                                   # recorded; cannot unblock
        return s["state"]


from matlab.channel import OutboundRouter  # noqa: E402
HOLDING = dict(OutboundRouter.HOLDING)
