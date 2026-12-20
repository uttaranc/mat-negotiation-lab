"""Policy-governed gate and router (DEV-04 part B; ENG-19; D1, D3; EC-01, EC-02).

The baseline Gate and OutboundRouter are kept unchanged, so the parity suite
still proves the Sprint 1 split. This module wires them to the signed policy:

- the gate's thresholds and budgets come from policy/mat_policy_v1.toml;
- rejection budgets are the durable, atomic, idempotent RejectionBudgets;
- a size above $100M is classified PROHIBITED internally (reason "prohibited");
  the negotiator still receives only FAIL, the counterparty nothing (EC-02);
- the router sends an OFFER or ACCEPT only through the Chapter 2 release desk
  (Sprint 7 part B, ENG-01): resolution, approval, release verification and
  authority changes all live there (E06), and the router cannot send a binding
  message any other way (D1: firm offers too; D3: release rechecks; EC-01).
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
from matlab.sim.policy_fixtures import STANDING_ID
from matlab.sim.release_fixtures import ReleaseFixture
from matlab.release import Gateway, ReleaseDesk
from matlab.release_config import ReleaseConfig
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


BINDING_STATUSES = frozenset({"OFFER", "ACCEPT"})


class BindingSendRefused(RuntimeError):
    """ENG-01: a binding message tried to leave by a path other than the release desk."""


class _RouterGateway(Gateway):
    """The release desk's gateway in the lab: delivery lands in the router's outbox,
    at the reply time the channel set. It is the only way OFFER and ACCEPT leave."""

    def __init__(self, router: "GovernedRouter") -> None:
        super().__init__()
        self.router = router

    def send(self, message_id: str, payload: dict) -> None:
        first = message_id not in self.delivered
        super().send(message_id, payload)
        if first:
            r = self.router
            nid = r.messages.get(message_id, {}).get("negotiation_id")
            r._binding_ok = True
            try:
                r._send(r.send_at.get(message_id, r.clock.now()), nid,
                        {"status": payload["type"], "terms": dict(payload["terms"])})
            finally:
                r._binding_ok = False


class GovernedRouter(OutboundRouter):
    """Sprint 7 part B (ENG-01): one transmission path. The router keeps its
    baseline interface (approval_queue, approve, outbox) but every OFFER and
    ACCEPT is resolved, approved and released by the Chapter 2 release desk
    (E06). It never sends a binding message itself; trying raises."""

    def __init__(self, audit, clock, gate: GovernedGate, store: ApprovalStore, cfg: ReleaseConfig,
                 standing_record_id: str = STANDING_ID, instrument: str = "equity_block") -> None:
        super().__init__(audit, clock)
        self.gate, self.store, self.cfg = gate, store, cfg
        self.standing_record_id, self.instrument = standing_record_id, instrument
        self.messages: Dict[str, dict] = {}
        self.send_at: Dict[str, float] = {}
        self.fixture = gate.fixture
        self._binding_ok = False
        # E11: onboarding dates by legal entity (lab clock). Kept in the governed layer so the
        # Sprint 1 split of EligibilityRecord stays mechanical. Unknown: treated as established.
        self.onboarded_at: Dict[str, float] = {}
        self.gateway = _RouterGateway(self)
        self.desk = ReleaseDesk(gate.bundle, cfg, store, self.gateway)
        # IC04-A: a governed configuration requires a check at transmission (eligibility re-read then)
        self.desk.require_transmission_checks = True
        self.desk.pre_transmission_checks.append(self._transmission_check)

    def _transmission_check(self, msg, ctx, now):
        s = self.gate.sessions.get(msg.get("negotiation_id"))
        if s is None:
            return "block:unknown_session"
        if self.gate.eligibility.check(s.counterparty_lei, s.security) is None:
            return "block:ineligible_at_transmission"
        return None

    def _send(self, at, nid, msg):
        if msg.get("status") in BINDING_STATUSES and not self._binding_ok:
            raise BindingSendRefused("binding messages leave only through the release desk")
        super()._send(at, nid, msg)

    # -- what is being authorized ------------------------------------------
    def _binding(self, d, proposal: dict, reply_due: float) -> Tuple[dict, dict]:
        s = self.gate.sessions[d.negotiation_id]
        now = self.clock.now()
        rec = [e["data"] for e in self.gate.audit.entries
               if e["event"] == "gate_decision" and e["data"]["ticket"] == d.ticket][-1]
        if s.kind == "block":
            price = self.gate.market.reference_price(s.security)
            amount = exact_notional(proposal["shares"], repr(price))
            instrument, kind = self.instrument, "block"
            min_score = self.gate.rules.min_score_pct_of_notional * float(amount)
        else:
            amount = exact_notional(proposal["facility_usd"], "1")
            instrument, kind = "nav_facility", "nav"
            min_score = self.gate.rules.nav_min_score_usd
        terms = dict(proposal)
        msg = {"negotiation_id": d.negotiation_id, "message_id": d.ticket, "counterparty": s.parent_lei,
               "security": s.security, "instrument": instrument, "type": proposal["action"],
               "notional": str(amount), "expires_at": reply_due + OFFER_VALID_SECONDS, "terms": terms,
               "versions": {"mandate": self.gate.rules.version, "authority_matrix": self.gate.bundle.policy.version,
                            "message_protocol": self.cfg.protocol_version}}
        # Limits of the lab world, recorded: the simulated market quotes no price time, so the
        # reference is treated as current; onboarding dates come from router.onboarded_at (E11),
        # and an entity with none recorded is treated as established; the gate has already
        # refused unlisted terms.
        ctx = {"kind": kind, "restricted": self.gate.eligibility.check(s.counterparty_lei, s.security) is None,
               "score": rec["score"], "min_score": min_score, "reference_time": now,
               "onboarded_at": self.onboarded_at.get(s.counterparty_lei, now - 10_000 * 24 * 3600),
               "terms_on_approved_list": True,
               "standing_record_id": self.standing_record_id}
        return msg, ctx

    def binding_message(self, ticket: str) -> dict:
        return dict(self.messages[ticket])

    def _refresh(self, ticket: str) -> None:
        """Release rechecks current restrictions (D3): refresh the live context."""
        q = self.desk.queue.get(ticket)
        if q is not None:
            s = self.gate.sessions[q["msg"]["negotiation_id"]]
            q["ctx"]["restricted"] = self.gate.eligibility.check(s.counterparty_lei, s.security) is None
            q["ctx"]["reference_time"] = self.clock.now()

    # -- routing -----------------------------------------------------------
    def route(self, d, proposal, reply_due):
        if d.token is Token.FAIL:
            return
        if d.token is Token.ESCALATED:
            self._send(reply_due, d.negotiation_id, self.HOLDING)
            return
        msg, ctx = self._binding(d, proposal, reply_due)
        self.messages[d.ticket] = msg
        self.send_at[d.ticket] = reply_due
        told = self.desk.submit(msg, ctx, self.clock.now())
        if told["token"] == "PASS":
            return                                                    # released through the desk
        q = self.desk.queue.get(d.ticket)
        if q is not None:
            d = dataclasses.replace(d, binding=True, tier=q["tier"].name)
            self.approval_queue[d.ticket] = (d, dict(proposal), reply_due)
            self.audit.write("approval_requested", ticket=d.ticket, tier=d.tier, type=proposal["action"])
        else:
            self.audit.write("release_not_queued", ticket=d.ticket,
                             reason=self.desk.rejected.get(d.ticket, "returned_or_referred"))
        self._send(reply_due, d.negotiation_id, self.HOLDING)          # the counterparty sees only this

    def approve(self, ticket: str, approver_id: str, signature_hex: str = "") -> None:
        d, proposal, due = self.approval_queue[ticket]
        now = self.clock.now()
        self._refresh(ticket)
        self.send_at[ticket] = max(due, now)
        scr = self.desk.screen(ticket, now)
        try:
            out = self.desk.decide(ticket, approver_id, "APPROVE", now, signature_hex,
                                   screen_fingerprint=scr["screen_fingerprint"])
        except ApprovalRefused as e:
            self.audit.write("approval_refused", ticket=ticket, approver=approver_id, reason=e.reason)
            raise
        if out != "RELEASED":
            if ticket not in self.desk.queue:
                self.approval_queue.pop(ticket, None)
            self.audit.write("release_refused", ticket=ticket, reason=out)
            raise ApprovalRefused(out.lower())
        self.audit.write("approval", ticket=ticket, approver=approver_id, tier=d.tier,
                         approval_id=self.desk.released[ticket]["approval_id"])
        self.approval_queue.pop(ticket)

    def decline(self, ticket: str, approver_id: str) -> None:
        now = self.clock.now()
        scr = self.desk.screen(ticket, now)
        self.desk.decide(ticket, approver_id, "DECLINE", now, screen_fingerprint=scr["screen_fingerprint"])
        self.approval_queue.pop(ticket, None)
        self.audit.write("approval_declined", ticket=ticket, approver=approver_id)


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
    fx = ReleaseFixture(work / "policy")
    cfg, bundle = fx.release_config()           # policy plus release configuration and committees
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
    router = GovernedRouter(audit, clock, gate, ApprovalStore(work / "approvals.sqlite"), cfg)
    channel = NegotiationChannel(gate, router, InboundFilter(history, audit), clock)
    return gate, channel, router, history, audit, key
