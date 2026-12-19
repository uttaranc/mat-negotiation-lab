"""Inbound filter, outbound router with approval queue, negotiation channel (Chapters 2, 5, 6).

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
from matlab.sim.models import *  # noqa: F401,F403
from matlab.history import *  # noqa: F401,F403
from matlab.gate import *  # noqa: F401,F403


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
