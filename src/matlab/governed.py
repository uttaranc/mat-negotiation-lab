"""Policy-governed gate and router (DEV-04 part B; ENG-19; D1, D3; EC-01, EC-02).

The baseline Gate and OutboundRouter are kept unchanged, so the parity suite
still proves the Sprint 1 split. This module wires them to the signed policy:

- the gate's thresholds and budgets come from policy/mat_policy_v1.toml;
- rejection budgets are the durable, atomic, idempotent RejectionBudgets;
- a size above $100M is classified PROHIBITED internally (reason "prohibited");
  the negotiator still receives only FAIL, the counterparty nothing (EC-02);
- the router sends an OFFER or ACCEPT only through ApprovalStore: a standing
  authorization record for STANDING, a signed approval from a registered
  approver with enough authority otherwise (D1: firm offers too);
- every release rechecks eligibility, restriction and authority at the moment
  of release (D3) and writes a durable release record first (EC-01).
"""
from __future__ import annotations

import dataclasses
import tempfile
import uuid
from pathlib import Path
from typing import Dict, Optional, Tuple

from matlab import *  # noqa: F401,F403  (same names as the baseline module)
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from matlab.approvals import ApprovalRefused, ApprovalStore, fingerprint
from matlab.authority import Authority, classify
from matlab.budgets import RejectionBudgets
from matlab.money import notional as exact_notional
from matlab.policyfile import PolicyBundle
from matlab.sim.policy_fixtures import STANDING_ID, PolicyFixture
from matlab.channel import InboundFilter, NegotiationChannel, OutboundRouter
from matlab.core import FakeClock, Token
from matlab.eligibility import EligibilityRecord, EligibilityStore
from matlab.gate import Gate
from matlab.history import HistoryStore
from matlab.policy import RuleSet, sign_rules
from matlab.record import AuditLog
from matlab.sim.models import BlockCostModel, FundRecord, MarketData, NavStressModel

POLICY_FIELDS = frozenset({"max_notional_usd", "standing_approval_max_usd", "desk_approval_max_usd",
                           "session_rejection_budget", "counterparty_rejection_budget",
                           "counterparty_window_seconds"})
OFFER_VALID_SECONDS = 30.0          # Chapter 2 message types: OFFER valid_for_seconds 30
BUDGET_REASON = {"parent_group": "counterparty_budget_exhausted", "negotiation": "session_budget_exhausted"}


class PolicyOverrideRefused(ValueError):
    pass


def ruleset_from_policy(bundle: PolicyBundle, **overrides) -> RuleSet:
    bad = sorted(set(overrides) & POLICY_FIELDS)
    if bad:
        raise PolicyOverrideRefused("policy values come only from the signed policy: " + ", ".join(bad))
    p = bundle.policy
    return RuleSet(version=f"policy-{p.version}", max_notional_usd=p.risk_max_cents / 100,
                   standing_approval_max_usd=p.standing_max_cents / 100,
                   desk_approval_max_usd=p.desk_max_cents / 100,
                   session_rejection_budget=p.per_negotiation,
                   counterparty_rejection_budget=p.per_parent_group,
                   counterparty_window_seconds=float(p.window_seconds), **overrides)


class GovernedGate(Gate):
    def __init__(self, *args, bundle: PolicyBundle, budgets: RejectionBudgets, fixture=None, **kw) -> None:
        super().__init__(*args, **kw)
        self.bundle, self.budgets, self.fixture = bundle, budgets, fixture
        self.audit.write("policy_loaded", version=bundle.policy.version, policy_sha256=bundle.policy.sha256,
                         signing_key_id=bundle.signing_key_id)

    def open_session(self, negotiation_id, authenticated_lei, kind, security=None, fund_id=None):
        token = super().open_session(negotiation_id, authenticated_lei, kind, security, fund_id)
        s = self.sessions.get(negotiation_id)
        if s is None:
            return token
        if self.budgets.open_negotiation(negotiation_id, s.parent_lei, self.clock.now()) is Token.ESCALATED:
            s.escalated = True
            self.suspended.add(s.parent_lei)
            return Token.ESCALATED
        return token

    def _reject(self, s, reason, score=None, parts=None):
        reason = "prohibited" if reason == "max_notional" else reason
        now = self.clock.now()
        s.rejections += 1
        q = self.cp_rejections[s.parent_lei]           # mirror kept for the baseline tests
        q.append(now)
        while q and now - q[0] > self.rules.counterparty_window_seconds:
            q.popleft()
        event_id = uuid.uuid4().hex
        token = self.budgets.record_rejection(event_id, s.negotiation_id, s.parent_lei, reason, now)
        if token is Token.ESCALATED:
            reached = self.budgets.budgets_reached(event_id)
            if self.budgets.parent_suspended(s.parent_lei):
                self.suspended.add(s.parent_lei)
            suffix = BUDGET_REASON[reached[0]] if reached else "suspended"
            return self._escalate(s, reason + "|" + suffix, score, parts)
        return self._finish(s, Token.FAIL, reason, score, parts)

    def clear_counterparty(self, parent_lei: str, approver_id: str, review_record_id: str = "",
                           signature_hex: str = "") -> None:
        """Only an authenticated desk lead with a recorded review (Chapter 7)."""
        self.budgets.clear_parent(self.bundle, parent_lei, approver_id, review_record_id, signature_hex,
                                  self.clock.now())
        self.suspended.discard(parent_lei)
        self.cp_rejections[parent_lei].clear()
        self.audit.write("counterparty_cleared", parent=parent_lei, approver=approver_id,
                         review_record_id=review_record_id)


class GovernedRouter(OutboundRouter):
    def __init__(self, audit, clock, gate: GovernedGate, store: ApprovalStore,
                 standing_record_id: str = STANDING_ID, instrument: str = "equity_block") -> None:
        super().__init__(audit, clock)
        self.gate, self.store = gate, store
        self.standing_record_id, self.instrument = standing_record_id, instrument
        self.messages: Dict[str, dict] = {}
        self.fixture = gate.fixture

    # -- what is being authorized ------------------------------------------
    def _binding(self, d, proposal: dict, reply_due: float) -> Tuple[dict, object]:
        s = self.gate.sessions[d.negotiation_id]
        if s.kind != "block":
            return None, "COMMITTEE"       # every binding financing goes to the investment committee
        price = self.gate.market.reference_price(s.security)
        amount = exact_notional(proposal["shares"], repr(price))
        msg = {"negotiation_id": d.negotiation_id, "message_id": d.ticket, "counterparty": s.parent_lei,
               "security": s.security, "instrument": self.instrument, "type": proposal["action"],
               "notional": str(amount), "expires_at": reply_due + OFFER_VALID_SECONDS,
               "terms": dict(proposal),
               "versions": {"mandate": self.gate.rules.version, "authority_matrix": self.gate.bundle.policy.version,
                            "message_protocol": "auth-v1.0"}}
        return msg, self._required(msg)

    def _required(self, msg: dict) -> Authority:
        s = self.gate.sessions[msg["negotiation_id"]]
        restricted = self.gate.eligibility.check(s.counterparty_lei, s.security) is None
        return classify(self.gate.bundle.policy, msg["notional"], msg["instrument"], restricted=restricted)

    def binding_message(self, ticket: str) -> dict:
        return dict(self.messages[ticket])

    # -- routing -----------------------------------------------------------
    def route(self, d, proposal, reply_due):
        if d.token is Token.FAIL:
            return
        if d.token is Token.ESCALATED:
            self._send(reply_due, d.negotiation_id, self.HOLDING)
            return
        msg, required = self._binding(d, proposal, reply_due)
        tier = required if isinstance(required, str) else required.name
        d = dataclasses.replace(d, binding=True, tier=tier)
        if msg is not None:
            self.messages[d.ticket] = msg
        if required is Authority.STANDING:
            try:
                aid = self.store.grant_standing(self.gate.bundle, msg, self.standing_record_id, required, self.clock.now())
                self._release(d.ticket, aid, msg, reply_due)
                return
            except ApprovalRefused as e:
                self.audit.write("standing_unavailable", ticket=d.ticket, reason=e.reason)
        self.approval_queue[d.ticket] = (d, dict(proposal), reply_due)
        self.audit.write("approval_requested", ticket=d.ticket, tier=tier, type=proposal["action"])
        self._send(reply_due, d.negotiation_id, self.HOLDING)

    def approve(self, ticket: str, approver_id: str, signature_hex: str = "") -> None:
        d, proposal, due = self.approval_queue[ticket]
        if d.tier == "COMMITTEE":
            self.audit.write("approval_refused", ticket=ticket, approver=approver_id, reason="committee_not_in_registry")
            raise ApprovalRefused("committee_not_in_registry")
        msg = self.messages[ticket]
        try:
            aid = self.store.grant(self.gate.bundle, msg, Authority[d.tier], approver_id, signature_hex, self.clock.now())
        except ApprovalRefused as e:
            self.audit.write("approval_refused", ticket=ticket, approver=approver_id, reason=e.reason)
            raise
        self.audit.write("approval", ticket=ticket, approver=approver_id, tier=d.tier, approval_id=aid)
        self.approval_queue.pop(ticket)
        self._release(ticket, aid, msg, max(due, self.clock.now()))

    def _release(self, ticket: str, approval_id: str, msg: dict, at: float) -> None:
        now = self.clock.now()
        try:
            self.store.consume_for_release(approval_id, self.gate.bundle, msg, self._required(msg), now)
        except ApprovalRefused as e:
            self.audit.write("release_refused", ticket=ticket, reason=e.reason)
            raise
        self._send(at, msg["negotiation_id"], {"status": msg["type"], "terms": dict(msg["terms"])})
        self.store.record_transmission(msg["message_id"], "TRANSMITTED", now)   # lab outbox: delivery is local


def sign_approval(router: GovernedRouter, approver_id: str, ticket: str) -> str:
    """Test helper: the approver signs the exact terms with their own key."""
    return router.fixture.approve_sig(approver_id, fingerprint(router.binding_message(ticket)))


def sign_clearance(gate: GovernedGate, approver_id: str, parent: str, review_record_id: str) -> str:
    return gate.fixture.clear_sig(approver_id, parent, review_record_id)


def build_demo(clock=None, workdir=None, **rule_overrides):
    """The baseline demo world, governed by a freshly signed copy of the
    repository policy. Returns (gate, channel, router, history, audit, key)
    like the baseline, so the baseline tests can run against it (P-21)."""
    clock = clock or FakeClock()
    work = Path(workdir or tempfile.mkdtemp(prefix="mat-governed-"))
    fx = PolicyFixture(work / "policy")
    bundle = fx.bundle()
    key = Ed25519PrivateKey.generate()
    payload, sig = sign_rules(ruleset_from_policy(bundle, **rule_overrides), key)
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
    budgets = RejectionBudgets(work / "budgets.sqlite", bundle.policy)
    gate = GovernedGate(payload, sig, key.public_key(), elig, market, BlockCostModel(), funds,
                        NavStressModel(), history, audit, clock, bundle=bundle, budgets=budgets, fixture=fx)
    router = GovernedRouter(audit, clock, gate, ApprovalStore(work / "approvals.sqlite"))
    channel = NegotiationChannel(gate, router, InboundFilter(history, audit), clock)
    return gate, channel, router, history, audit, key
