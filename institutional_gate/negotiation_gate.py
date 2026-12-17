"""
negotiation_gate.py

Reference implementation of a history-conditioned negotiation gate with
opaque responses and cross-session rejection budgets.

Confidential. Prepared for Amazon IP team review, December 16, 2026.
Illustrative only: not production code and not a drafted patent claim.

DESIGN RULE
    The gate takes ONLY the commercial terms from a proposal. History,
    costs, market data, eligibility, counterparty identity, rule versions
    and approval tiers all come from the gate's own stores. When any of
    these is missing, the gate assumes the case least favorable to the firm.

CONSERVATIVE CLAIMS RULE
    A counterparty claim that would improve the firm's position (for
    example "no other dealer has seen this block") is recorded but never
    used unless a verified source confirms it. A counterparty claim that
    worsens the firm's position (for example "two other dealers are
    pricing this") is accepted as true.

WHAT THE NEGOTIATOR SEES
    Only a token: PASS, FAIL or ESCALATED. Reasons, scores, distances and
    approval tiers go to a hash-chained internal audit log.

WHAT THE COUNTERPARTY SEES
    A non-binding offer after PASS; a binding acceptance only after the
    required approval; a single neutral holding message for anything that
    needs a person (approval or escalation, indistinguishable); nothing at
    all after FAIL. Every reply leaves at a fixed interval after the
    counterparty's message, however many internal revisions it took.

Requires: Python 3.9+, the 'cryptography' package (Ed25519 signatures).
In production the signing key would live in a managed key service and the
audit log in write-once storage; both are simplified here.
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

NoneType = type(None)


# ---------------------------------------------------------------- utilities

def canonical(obj) -> bytes:
    """Deterministic JSON encoding used for hashing and signing."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class Token(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    ESCALATED = "ESCALATED"


class Clock:
    def now(self) -> float:
        raise NotImplementedError

    def sleep(self, seconds: float) -> None:
        raise NotImplementedError


class RealClock(Clock):
    def now(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        if seconds > 0:
            time.sleep(seconds)


class FakeClock(Clock):
    """Deterministic clock for tests."""

    def __init__(self, start: float = 1_000.0) -> None:
        self.t = start

    def now(self) -> float:
        return self.t

    def sleep(self, seconds: float) -> None:
        self.t += max(0.0, seconds)

    def advance(self, seconds: float) -> None:
        self.t += seconds


# ---------------------------------------------------------------- audit log

class AuditLog:
    """Append-only, hash-chained record. Each entry commits to the previous
    one, so any edit, deletion or reordering breaks verification. Reasons
    for every decision are written here and nowhere else."""

    GENESIS = "0" * 64

    def __init__(self, path: Optional[str] = None) -> None:
        self.entries: List[dict] = []
        self.path = path

    def write(self, event: str, **data) -> dict:
        prev = self.entries[-1]["hash"] if self.entries else self.GENESIS
        body = {"seq": len(self.entries), "event": event, "data": data, "prev": prev}
        entry = dict(body, hash=sha256_hex(canonical(body)))
        self.entries.append(entry)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(canonical(entry).decode("utf-8") + "\n")
        return entry

    def head(self) -> str:
        return self.entries[-1]["hash"] if self.entries else self.GENESIS

    def verify(self) -> bool:
        prev = self.GENESIS
        for i, e in enumerate(self.entries):
            body = {"seq": e["seq"], "event": e["event"], "data": e["data"], "prev": e["prev"]}
            if e["seq"] != i or e["prev"] != prev or sha256_hex(canonical(body)) != e["hash"]:
                return False
            prev = e["hash"]
        return True


# ---------------------------------------------------------------- rules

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


# ---------------------------------------------------------------- gate-owned stores

@dataclass
class EligibilityRecord:
    lei: str
    parent_lei: str              # budgets are counted at the parent, so affiliates share one
    kyc_aml_cleared: bool
    nda_in_place: bool
    mandate_ok: bool
    credit_line_usd: float


class EligibilityStore:
    def __init__(self) -> None:
        self.records: Dict[str, EligibilityRecord] = {}
        self.restricted_securities: set = set()   # restricted list and MNPI watch list

    def add(self, rec: EligibilityRecord) -> None:
        self.records[rec.lei] = rec

    def check(self, lei: str, security: Optional[str] = None) -> Optional[EligibilityRecord]:
        rec = self.records.get(lei)
        if rec is None or not (rec.kyc_aml_cleared and rec.nda_in_place and rec.mandate_ok):
            return None
        if security is not None and security in self.restricted_securities:
            return None
        return rec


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


@dataclass(frozen=True)
class DisclosureEvent:
    kind: str     # first_look_attested | first_look_claimed | shown_to_other_dealer
    source: str   # venue | internal | counterparty
    detail: str = ""


VERIFIED_SOURCES = frozenset({"venue", "internal"})


class HistoryStore:
    """The gate's own record of who has seen each deal."""

    def __init__(self) -> None:
        self.events: Dict[str, List[DisclosureEvent]] = defaultdict(list)

    def record(self, negotiation_id: str, event: DisclosureEvent) -> None:
        self.events[negotiation_id].append(event)

    def verified_sole_first_look(self, negotiation_id: str) -> bool:
        ev = self.events.get(negotiation_id, [])
        # Adverse information counts from ANY source, including the counterparty.
        if any(e.kind == "shown_to_other_dealer" for e in ev):
            return False
        # Favorable information counts only from a verified source.
        return any(e.kind == "first_look_attested" and e.source in VERIFIED_SOURCES for e in ev)


# ---------------------------------------------------------------- proposal schemas

BLOCK_SCHEMA = {
    "negotiation_id": (str,), "round": (int,), "action": (str,), "final": (bool,),
    "shares": (int,), "discount_pct": (int, float), "lockout_days": (int,),
    "exclusive": (bool,), "settlement": (str,),
}
NAV_SCHEMA = {
    "negotiation_id": (str,), "round": (int,), "action": (str,), "final": (bool,),
    "facility_usd": (int, float), "spread_bps": (int, float), "ltv_trigger_pct": (int, float),
    "cure_business_days": (int,), "governing_law": (str,),
    "indemnity_cap_usd": (int, float, NoneType), "maturity_date": (str,),
}
ACTIONS = frozenset({"OFFER", "ACCEPT"})   # ACCEPT is the only binding action


def validate(p, schema) -> Optional[str]:
    """Strict: no missing fields, no extra fields, exact types, sane ranges.
    Extra fields are rejected, so a proposal cannot carry costs, scores,
    identities, eligibility flags or labels of its own."""
    if not isinstance(p, dict):
        return "not_an_object"
    extra, missing = set(p) - set(schema), set(schema) - set(p)
    if extra:
        return "unexpected_fields:" + ",".join(sorted(extra))
    if missing:
        return "missing_fields:" + ",".join(sorted(missing))
    for key, types in schema.items():
        v = p[key]
        if isinstance(v, bool) and bool not in types:
            return "type:" + key
        if not isinstance(v, types):
            return "type:" + key
        if isinstance(v, float) and not math.isfinite(v):
            return "not_finite:" + key
    if p["action"] not in ACTIONS or p["round"] < 1:
        return "action_or_round"
    if schema is BLOCK_SCHEMA:
        if p["shares"] <= 0 or not 0 <= p["discount_pct"] <= 20 or p["lockout_days"] < 0:
            return "range"
    else:
        if p["facility_usd"] <= 0 or p["spread_bps"] < 0 or not 0 < p["ltv_trigger_pct"] < 100:
            return "range"
        if p["cure_business_days"] < 0:
            return "range"
        if p["indemnity_cap_usd"] is not None and p["indemnity_cap_usd"] <= 0:
            return "range"
        try:
            date.fromisoformat(p["maturity_date"])
        except ValueError:
            return "maturity_date"
    return None


# ---------------------------------------------------------------- scoring

def block_score(p: dict, notional: float, unwind_pct: float, cost: BlockCostModel,
                sole_first_look: bool) -> Tuple[float, dict]:
    parts = {
        "discount_captured": notional * p["discount_pct"] / 100.0,
        "unwind_cost": -notional * unwind_pct,
        "lockout_value": notional * cost.lockout_value_pct
        if p["lockout_days"] >= cost.lockout_days_for_credit else 0.0,
        "carry_cost": -notional * cost.carry_rate * cost.hold_days / 365.0,
        # Exclusivity removes leakage only when the gate's record shows a
        # verified first and sole look. It cannot refund past disclosure.
        "leakage_cost": 0.0 if (p["exclusive"] and sole_first_look) else -notional * cost.leakage_pct,
    }
    return sum(parts.values()), parts


def nav_score(p: dict, fund: FundRecord, rules: RuleSet, stress: NavStressModel) -> Tuple[float, dict]:
    start_ltv = p["facility_usd"] * 100.0 / fund.pledged_pool_value_usd
    headroom = round(p["ltv_trigger_pct"] - start_ltv, 6)
    ref_headroom = round(rules.nav_reference_trigger_pct - start_ltv, 6)
    notice = fund.capital_call_notice_days
    parts = {
        "spread_saved": (rules.nav_reference_spread_bps - p["spread_bps"]) / 10_000.0 * p["facility_usd"],
        "expected_breach_cost": -stress.breach_probability(headroom)
        * stress.breach_cost(p["cure_business_days"], notice),
        "reference_breach_cost_avoided": stress.breach_probability(ref_headroom)
        * stress.breach_cost(rules.nav_reference_cure_days, notice),
    }
    return sum(parts.values()), parts


# ---------------------------------------------------------------- gate

@dataclass
class Session:
    negotiation_id: str
    counterparty_lei: str        # from the authenticated channel, never from a proposal
    parent_lei: str
    kind: str                    # block | nav
    security: Optional[str] = None
    fund_id: Optional[str] = None
    rejections: int = 0
    escalated: bool = False


@dataclass(frozen=True)
class Decision:
    """Internal. Only `token` ever reaches the negotiator."""
    ticket: str
    token: Token
    negotiation_id: Optional[str]
    binding: bool = False
    tier: Optional[str] = None


class Gate:
    def __init__(self, rules_payload: bytes, rules_signature: bytes, public_key: Ed25519PublicKey,
                 eligibility: EligibilityStore, market: MarketData, cost: BlockCostModel,
                 funds: Dict[str, FundRecord], stress: NavStressModel, history: HistoryStore,
                 audit: AuditLog, clock: Clock) -> None:
        self.rules = load_signed_rules(rules_payload, rules_signature, public_key)
        self.rules_hash = sha256_hex(rules_payload)
        self.eligibility, self.market, self.cost = eligibility, market, cost
        self.funds, self.stress, self.history = funds, stress, history
        self.audit, self.clock = audit, clock
        self.sessions: Dict[str, Session] = {}
        self.cp_rejections: Dict[str, Deque[float]] = defaultdict(deque)
        self.suspended: set = set()
        self.decisions: Dict[str, Decision] = {}
        self.negotiator_defects = 0
        self.alerts: List[str] = []
        self.audit.write("rules_loaded", version=self.rules.version, rules_hash=self.rules_hash)

    # -- sessions ------------------------------------------------------
    def open_session(self, negotiation_id: str, authenticated_lei: str, kind: str,
                     security: Optional[str] = None, fund_id: Optional[str] = None) -> Token:
        """Called by the orchestrator after the channel has authenticated the
        counterparty. Eligibility is checked here, before turn one."""
        rec = self.eligibility.check(authenticated_lei, security)
        if rec is None:
            self.audit.write("session_refused", negotiation_id=negotiation_id,
                             lei=authenticated_lei, reason="eligibility")
            return Token.FAIL
        s = Session(negotiation_id, rec.lei, rec.parent_lei, kind, security, fund_id)
        self.sessions[negotiation_id] = s
        if rec.parent_lei in self.suspended:
            s.escalated = True
            self.audit.write("session_opened_escalated", negotiation_id=negotiation_id,
                             parent=rec.parent_lei, reason="counterparty_suspended")
            return Token.ESCALATED
        self.audit.write("session_opened", negotiation_id=negotiation_id, parent=rec.parent_lei, kind=kind)
        return Token.PASS

    def clear_counterparty(self, parent_lei: str, approver: str) -> None:
        """A person lifts a suspension after review."""
        self.suspended.discard(parent_lei)
        self.cp_rejections[parent_lei].clear()
        self.audit.write("counterparty_cleared", parent=parent_lei, approver=approver)

    # -- evaluation ----------------------------------------------------
    def evaluate(self, proposal) -> Decision:
        start = self.clock.now()
        decision = self._decide(proposal)
        self._pad(start)
        return decision

    def _pad(self, start: float) -> None:
        """Every decision takes the same time. If the work overruns the
        window, pad to the next whole window and raise an alert."""
        window = self.rules.gate_response_seconds
        elapsed = self.clock.now() - start
        target = window
        if elapsed > window:
            target = window * math.ceil(elapsed / window)
            self._alert("gate_timing_overrun")
        self.clock.sleep(target - elapsed)

    def _decide(self, p) -> Decision:
        nid = p.get("negotiation_id") if isinstance(p, dict) else None
        s = self.sessions.get(nid) if isinstance(nid, str) else None
        if s is None:
            return self._defect(nid, "unknown_session")
        if s.escalated or s.parent_lei in self.suspended:
            s.escalated = True
            return self._finish(s, Token.ESCALATED, "session_escalated_or_counterparty_suspended")
        err = validate(p, BLOCK_SCHEMA if s.kind == "block" else NAV_SCHEMA)
        if err:
            return self._defect(nid, "schema:" + err)
        rec = self.eligibility.check(s.counterparty_lei, s.security)
        if rec is None:
            return self._escalate(s, "eligibility_changed")
        return self._decide_block(s, p, rec) if s.kind == "block" else self._decide_nav(s, p)

    def _decide_block(self, s: Session, p: dict, rec: EligibilityRecord) -> Decision:
        r = self.rules
        price = self.market.reference_price(s.security)
        unwind = self.market.unwind_pct(s.security, p["shares"])
        if price is None or unwind is None:
            return self._data_gap(s, "missing_market_data")
        notional = p["shares"] * price
        if notional > r.max_notional_usd:
            return self._reject(s, "max_notional")
        if notional > rec.credit_line_usd:
            return self._reject(s, "credit_line")
        if p["discount_pct"] < r.absolute_floor_discount_pct:
            return self._reject(s, "absolute_floor")
        if p["settlement"] not in r.allowed_settlement:
            return self._escalate(s, "unlisted_settlement:" + p["settlement"])
        sole = self.history.verified_sole_first_look(s.negotiation_id)
        score, parts = block_score(p, notional, unwind, self.cost, sole)
        if score < r.min_score_pct_of_notional * notional:
            return self._reject(s, "score_below_minimum", score, parts)
        binding = p["action"] == "ACCEPT"
        tier = None
        if binding:
            tier = ("STANDING" if notional <= r.standing_approval_max_usd
                    else "DESK" if notional <= r.desk_approval_max_usd else "RISK")
        return self._finish(s, Token.PASS, "pass", score, parts, binding, tier)

    def _decide_nav(self, s: Session, p: dict) -> Decision:
        r = self.rules
        fund = self.funds.get(s.fund_id)
        if fund is None:
            return self._data_gap(s, "missing_fund_record")
        start_ltv = p["facility_usd"] * 100.0 / fund.pledged_pool_value_usd
        headroom = round(p["ltv_trigger_pct"] - start_ltv, 6)
        # Red lines are checked on VALUES, never on labels the negotiator supplies.
        if p["cure_business_days"] < r.nav_min_cure_business_days:
            return self._reject(s, "red_line:cure_period")
        if headroom < r.nav_min_trigger_headroom_pts:
            return self._reject(s, "red_line:trigger_headroom")
        if p["indemnity_cap_usd"] is None:
            return self._reject(s, "red_line:uncapped_indemnity")
        if p["governing_law"] not in r.nav_approved_governing_law:
            return self._reject(s, "red_line:governing_law")
        if date.fromisoformat(p["maturity_date"]) > date.fromisoformat(fund.fund_term_end):
            return self._reject(s, "red_line:maturity_beyond_fund_term")
        leverage = (fund.existing_borrowing_usd + p["facility_usd"]) * 100.0 / fund.total_nav_usd
        if leverage > fund.leverage_limit_pct:
            return self._reject(s, "red_line:fund_leverage")
        score, parts = nav_score(p, fund, r, self.stress)
        if score < r.nav_min_score_usd:
            return self._reject(s, "score_below_minimum", score, parts)
        binding = p["action"] == "ACCEPT"
        return self._finish(s, Token.PASS, "pass", score, parts, binding, "COMMITTEE" if binding else None)

    # -- outcomes ------------------------------------------------------
    def _finish(self, s: Optional[Session], token: Token, reason: str, score=None, parts=None,
                binding: bool = False, tier: Optional[str] = None, nid: Optional[str] = None) -> Decision:
        ticket = uuid.uuid4().hex
        d = Decision(ticket, token, s.negotiation_id if s else nid, binding, tier)
        self.decisions[ticket] = d
        self.audit.write("gate_decision", ticket=ticket, negotiation_id=d.negotiation_id,
                         counterparty=s.parent_lei if s else None, token=token.value, reason=reason,
                         score=None if score is None else round(score, 2), parts=parts,
                         binding=binding, tier=tier, rules_version=self.rules.version,
                         rules_hash=self.rules_hash, at=self.clock.now())
        return d

    def _reject(self, s: Session, reason: str, score=None, parts=None) -> Decision:
        """A rejection the counterparty could learn from. Charged to the
        session and to the counterparty's parent across all sessions."""
        now = self.clock.now()
        s.rejections += 1
        q = self.cp_rejections[s.parent_lei]
        q.append(now)
        while q and now - q[0] > self.rules.counterparty_window_seconds:
            q.popleft()
        if len(q) >= self.rules.counterparty_rejection_budget:
            self.suspended.add(s.parent_lei)
            return self._escalate(s, reason + "|counterparty_budget_exhausted", score, parts)
        if s.rejections >= self.rules.session_rejection_budget:
            return self._escalate(s, reason + "|session_budget_exhausted", score, parts)
        return self._finish(s, Token.FAIL, reason, score, parts)

    def _escalate(self, s: Session, reason: str, score=None, parts=None) -> Decision:
        s.escalated = True
        return self._finish(s, Token.ESCALATED, reason, score, parts)

    def _defect(self, nid, reason: str) -> Decision:
        """Our own negotiator produced something invalid. Not charged to the
        counterparty; counted and alerted to engineering instead."""
        self.negotiator_defects += 1
        if self.negotiator_defects >= self.rules.negotiator_defect_alert:
            self._alert("negotiator_defects")
        return self._finish(None, Token.FAIL, "internal_defect:" + reason, nid=nid if isinstance(nid, str) else None)

    def _data_gap(self, s: Session, reason: str) -> Decision:
        self._alert(reason)
        return self._finish(s, Token.FAIL, "data_gap:" + reason)

    def _alert(self, name: str) -> None:
        self.alerts.append(name)
        self.audit.write("alert", name=name, at=self.clock.now())


# ---------------------------------------------------------------- inbound filter

class InboundRejected(Exception):
    pass


class InboundFilter:
    """Parses counterparty messages into a fixed structure. Free text is
    quarantined and never reaches the negotiator. Claims are recorded in
    the gate's history under the conservative claims rule and are not
    passed on to the negotiator."""

    ALLOWED = frozenset({"negotiation_id", "round", "action", "terms", "claims", "note"})
    MAX_STRING = 64

    def __init__(self, history: HistoryStore, audit: AuditLog) -> None:
        self.history, self.audit = history, audit
        self.quarantine: List[dict] = []

    def parse(self, raw) -> dict:
        if not isinstance(raw, dict) or not isinstance(raw.get("negotiation_id"), str):
            raise InboundRejected("malformed message")
        nid = raw["negotiation_id"]
        unknown = set(raw) - self.ALLOWED
        if raw.get("note") or unknown:
            self.quarantine.append({"negotiation_id": nid, "note": raw.get("note"),
                                    "unknown_fields": sorted(unknown)})
            self.audit.write("inbound_quarantined", negotiation_id=nid, fields=sorted(unknown | {"note"}))
        claims = raw.get("claims") or {}
        if isinstance(claims, dict):
            if claims.get("sole_dealer") is True:
                self.history.record(nid, DisclosureEvent("first_look_claimed", "counterparty"))
            n = claims.get("other_dealers_shown")
            if isinstance(n, int) and not isinstance(n, bool) and n > 0:
                self.history.record(nid, DisclosureEvent("shown_to_other_dealer", "counterparty", str(n)))
        terms = {}
        for k, v in (raw.get("terms") or {}).items():
            if not isinstance(k, str) or len(k) > self.MAX_STRING:
                continue
            if isinstance(v, str) and len(v) > self.MAX_STRING:
                self.quarantine.append({"negotiation_id": nid, "field": k, "value": v})
                continue
            if isinstance(v, (str, int, float, bool, NoneType)):
                terms[k] = v
        return {"negotiation_id": nid, "round": raw.get("round"), "action": raw.get("action"), "terms": terms}


# ---------------------------------------------------------------- outbound

class OutboundRouter:
    """Two ways out, both behind the gate. Non-binding offers leave after
    PASS. Binding acceptances leave only after the approval tier clears
    them. Approval and escalation produce the same holding message."""

    HOLDING = {"status": "HOLDING", "message": "Under review. No commercial commitment has been made."}

    def __init__(self, audit: AuditLog, clock: Clock) -> None:
        self.audit, self.clock = audit, clock
        self.outbox: List[dict] = []
        self.approval_queue: Dict[str, Tuple[Decision, dict, float]] = {}

    def route(self, d: Decision, proposal: dict, reply_due: float) -> None:
        if d.token is Token.FAIL:
            return                                     # nothing leaves the firm
        if d.token is Token.ESCALATED:
            self._send(reply_due, d.negotiation_id, self.HOLDING)
            return
        if not d.binding:
            self._send(reply_due, d.negotiation_id, {"status": "OFFER", "terms": dict(proposal)})
            return
        if d.tier == "STANDING":
            self.audit.write("approval", ticket=d.ticket, approver="standing_approval")
            self._send(reply_due, d.negotiation_id, {"status": "ACCEPT", "terms": dict(proposal)})
            return
        self.approval_queue[d.ticket] = (d, dict(proposal), reply_due)
        self.audit.write("approval_requested", ticket=d.ticket, tier=d.tier)
        self._send(reply_due, d.negotiation_id, self.HOLDING)

    def approve(self, ticket: str, approver: str) -> None:
        d, proposal, due = self.approval_queue.pop(ticket)
        self.audit.write("approval", ticket=ticket, approver=approver, tier=d.tier)
        self._send(max(due, self.clock.now()), d.negotiation_id, {"status": "ACCEPT", "terms": proposal})

    def decline(self, ticket: str, approver: str) -> None:
        self.approval_queue.pop(ticket)
        self.audit.write("approval_declined", ticket=ticket, approver=approver)

    def _send(self, at: float, nid: Optional[str], msg: dict) -> None:
        self.outbox.append({"send_at": at, "negotiation_id": nid, "message": dict(msg)})
        self.audit.write("outbound", negotiation_id=nid, status=msg["status"], send_at=at)


# ---------------------------------------------------------------- channel

class NegotiationChannel:
    """The only interface the negotiator uses. It receives filtered messages
    and gets back a token for each proposal. Nothing else."""

    def __init__(self, gate: Gate, router: OutboundRouter, inbound: InboundFilter, clock: Clock) -> None:
        self.gate, self.router, self.inbound, self.clock = gate, router, inbound, clock
        self.inbound_at: Dict[str, float] = {}

    def receive(self, raw: dict) -> dict:
        msg = self.inbound.parse(raw)
        self.inbound_at[msg["negotiation_id"]] = self.clock.now()
        return msg

    def propose(self, proposal) -> Token:
        d = self.gate.evaluate(proposal)
        if d.token is not Token.FAIL and d.negotiation_id is not None:
            self.router.route(d, proposal, self._reply_due(d.negotiation_id))
        return d.token

    def _reply_due(self, nid: str) -> float:
        """Every reply leaves a fixed interval after the counterparty's
        message, however many internal revisions it took."""
        window = self.gate.rules.reply_window_seconds
        start = self.inbound_at.get(nid, self.clock.now())
        elapsed = self.clock.now() - start
        if elapsed <= window:
            return start + window
        self.gate._alert("reply_timing_overrun")
        return start + window * math.ceil(elapsed / window)


# ---------------------------------------------------------------- exchange table checks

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


# ---------------------------------------------------------------- demo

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


if __name__ == "__main__":
    gate, channel, router, history, audit, _ = build_demo()

    gate.open_session("HL-SOLE", "CPL-LEI", "block", security="XYZ")
    history.record("HL-SOLE", DisclosureEvent("first_look_attested", "venue"))
    print("Shown first and alone, 2.45% with lockout and exclusivity:",
          channel.propose(block_proposal("HL-SOLE")).value)

    gate.open_session("HL-SHOPPED", "CPL-LEI", "block", security="XYZ")
    channel.receive({"negotiation_id": "HL-SHOPPED", "claims": {"other_dealers_shown": 2}})
    print("Same terms, two dealers already shown:",
          channel.propose(block_proposal("HL-SHOPPED")).value)

    print("Audit chain verifies:", audit.verify())
    for e in audit.entries:
        if e["event"] == "gate_decision":
            print("  internal:", e["data"]["negotiation_id"], e["data"]["token"],
                  e["data"]["reason"], e["data"]["score"])
