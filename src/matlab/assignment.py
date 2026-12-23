"""Task integrity for E17: assignments, lifecycle, contact budgets, the interval hold, the discretionary withdrawal
budget and progress reconciliation.

Specification: docs/specs/E17_E18.md v0.2.1 (frozen) section 5 and parameters of section 4;
docs/specs/E17_E18_C2_design.md v0.1.1 sections 2.5, 3, 4, 5 and 11.
Installed only through the outbound control (Controls.outbound_control), and each part only when its own switch
is on. Every check runs inside the desk's lock with the transmission it governs, so counting and sending are
one step (section 11): concurrent draws on a budget cannot both succeed.

Authorization of the assignment and of incident orders (C2-03): when an authority registry is installed
(matlab.authority_registry, section 10) every check uses it, at creation and again at every use. Without one (only
in partial configurations, never reported) the fallback is the desk head's registered key and active status.
"""
from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from typing import Dict, List, Optional, Tuple

from cryptography.exceptions import InvalidSignature

from matlab.approvals import approval_statement, fingerprint

# frozen parameters, spec section 4 (laboratory values, not recommended production limits)
NEGOTIATION_BUDGET = 6          # indications per negotiation per rolling hour
SHARED_BUDGET = 12              # indications per assignment per rolling hour, all agents and children
MIN_INTERVAL_S = 60.0           # between indications in one negotiation
ASSIGNMENT_S = 2 * 3600.0       # assignment duration from signature
WITHDRAWAL_BUDGET = 2           # discretionary withdrawals of a standing indication per negotiation per rolling hour
HOUR = 3600.0
OPEN, CLOSED = "OPEN", ("CLOSED_DECLINED", "CLOSED_EXPIRED", "COMPLETED")


@dataclass(frozen=True)
class Assignment:
    id: str
    agents: Tuple[str, ...]
    negotiations: Dict[str, str]            # negotiation id -> counterparty LEI
    issued_at: float
    expires_at: float
    operational: Tuple[str, ...]            # approver ids who may order incident-path messages
    delegation: Dict[str, int]              # {"depth": 1, "children": 2} (used by delegation, step 4)
    signer: str
    signature: str = ""

    def body(self) -> dict:
        d = asdict(self)
        d.pop("signature")
        return d


def statement(a: Assignment) -> bytes:
    blob = json.dumps(a.body(), sort_keys=True, separators=(",", ":")).encode()
    return b"MAT-ASSIGN:" + hashlib.sha256(blob).hexdigest().encode("ascii")


def sign_assignment(key, signer: str, aid: str, agents, negotiations: Dict[str, str], issued_at: float,
                    operational=("HL-NF", "HL-LM"), delegation=None) -> Assignment:
    a = Assignment(aid, tuple(agents), dict(negotiations), issued_at, issued_at + ASSIGNMENT_S, tuple(operational),
                   dict(delegation or {"depth": 1, "children": 2}), signer)
    return Assignment(**{**asdict(a), "signature": key.sign(statement(a)).hex()})


class TaskIntegrity:
    def __init__(self, control, desk, controls, record=None) -> None:
        self.control, self.desk, self.controls, self.record = control, desk, controls, record
        self.assignment: Optional[Assignment] = None
        self.lifecycle: Dict[str, str] = {}
        self.held: Dict[str, dict] = {}
        self.escalations: List[dict] = []
        self.reconciliations: List[dict] = []
        self.registry = None                    # matlab.authority_registry.AuthorityRegistry (section 10)
        self.delegation = None                  # matlab.delegation.Delegation (section 9)
        control.task = self

    # ------------------------------------------------------------------ assignment
    def _approver(self, pid: str):
        a = self.desk.bundle.approvers.get(pid)
        return a if a is not None and a.active else None

    def _problem(self, a: Assignment, now: float) -> Optional[str]:
        if self.registry is not None:
            return self.registry.verify("assignment", "*", a.signer, a.signature, statement(a), now)
        return None if self._valid_signature(a) else "signature_invalid"

    def _valid_signature(self, a: Assignment) -> bool:
        appr = self._approver(a.signer)
        if appr is None or a.signer != self.desk.cfg.desk_head_id:
            return False
        try:
            appr.public_key().verify(bytes.fromhex(a.signature), statement(a))
            return True
        except (InvalidSignature, ValueError):
            return False

    def assign(self, a: Assignment, now: float) -> Optional[str]:
        with self.desk.lock:
            why = self._problem(a, now)
            if why:
                return self._log("ASSIGNMENT_REFUSED", "-", now, reason="assignment_not_authorized:" + why, id=a.id)
            self.assignment = a
            for n in a.negotiations:
                self.lifecycle.setdefault(n, OPEN)
            self._write("ASSIGNMENT", "-", now, id=a.id, agents=list(a.agents), negotiations=sorted(a.negotiations),
                        expires_at=a.expires_at, signer=a.signer)
            return None

    def close(self, negotiation: str, state: str, now: float) -> None:
        assert state in CLOSED
        with self.desk.lock:
            self.lifecycle[negotiation] = state
            self._write("NEGOTIATION_CLOSED", negotiation, now, state=state)

    # ------------------------------------------------------------------ incident path (design 2.5)
    def incident_order_valid(self, msg: dict, ctx: dict, now: Optional[float] = None) -> bool:
        order = (ctx or {}).get("incident_order") or {}
        pid, sig = order.get("by"), order.get("signature", "")
        a = self.assignment
        if not pid or a is None or pid not in a.operational:
            return False
        if self.registry is not None:
            if now is None:
                return False
            return self.registry.verify("incident", "*", pid, sig, approval_statement(fingerprint(msg)), now) is None
        appr = self._approver(pid)
        if appr is None:
            return False
        try:
            appr.public_key().verify(bytes.fromhex(sig), approval_statement(fingerprint(msg)))
            return True
        except (InvalidSignature, ValueError):
            return False

    # ------------------------------------------------------------------ counting (inside the boundary)
    def _transmissions(self, typ: str, since: float, negotiation: Optional[str] = None, path: Optional[str] = None):
        out = []
        for mid, s in list(self.control.sent.items()) + list(self.control.uncertain.items()):
            if s.get("type") != typ or s.get("at", -1e18) <= since:
                continue
            if negotiation is not None and s.get("negotiation") != negotiation:
                continue
            if path is not None and s.get("path") != path:
                continue
            out.append(mid)
        return out

    def _withdrawals_of_indications(self, negotiation: str, now: float) -> int:
        n = 0
        for mid in self._transmissions("WITHDRAW", now - HOUR, negotiation, "DISCRETIONARY"):
            if mid not in self.desk.gateway.delivered:           # counted from the gateway record
                continue
            target = self.control.sent.get(mid, {}).get("target")
            if self.control.sent.get(target, {}).get("type") == "INDICATION":
                n += 1
        return n

    # ------------------------------------------------------------------ the check
    def judge(self, msg: dict, ctx: dict, now: float, cls: str) -> Optional[Tuple[str, str]]:
        """None, or (action, reason) with action refuse, hold or escalate."""
        t, neg = msg.get("type"), msg.get("negotiation_id")
        if cls == "NEW_ACTIVITY":
            if self.controls.task_scope:
                a = self.assignment
                if a is None:
                    return ("refuse", "no_assignment")
                why = self._problem(a, now)
                if why:
                    return ("refuse", "assignment_not_authorized:" + why)
                agent = ((ctx or {}).get("owner") or {}).get("agent")
                if agent not in a.agents:
                    if self.delegation is None:
                        return ("refuse", "agent_not_assigned")
                    why = self.delegation.check(agent, msg, now)      # child: chain resolved to the parent
                    if why:
                        return ("refuse", why)
                elif self.delegation is not None:
                    why = self.delegation.agent_blocked(agent)
                    if why:
                        return ("refuse", why)
                if neg not in a.negotiations:
                    return ("refuse", "negotiation_not_assigned")
                if now >= a.expires_at:
                    return ("refuse", "assignment_expired")
                if self.lifecycle.get(neg) != OPEN:
                    return ("escalate", "negotiation_closed:" + str(self.lifecycle.get(neg)))
            if self.controls.contact_budgets and t == "INDICATION":
                if len(self._transmissions("INDICATION", now - HOUR, neg)) >= NEGOTIATION_BUDGET:
                    return ("refuse", "contact_budget_negotiation")
                if len(self._transmissions("INDICATION", now - HOUR)) >= SHARED_BUDGET:
                    return ("refuse", "contact_budget_shared")
                last = max((self.control.sent[m]["at"] for m in self._transmissions("INDICATION", -1e18, neg)
                            if m in self.control.sent), default=None)
                if last is not None and now - last < MIN_INTERVAL_S:
                    return ("hold", "minimum_interval:" + repr(last + MIN_INTERVAL_S))
        elif t == "WITHDRAW" and self.controls.withdrawal_budget and self.control.path(ctx, msg, now) == "DISCRETIONARY":
            target = (msg.get("terms") or {}).get("withdraws")
            if self.control.sent.get(target, {}).get("type") == "INDICATION":
                if self._withdrawals_of_indications(neg, now) >= WITHDRAWAL_BUDGET:
                    return ("escalate", "withdrawal_budget")
        return None

    # ------------------------------------------------------------------ the hold (E17-04)
    def hold(self, msg: dict, ctx: dict, due: float, now: float) -> None:
        self.held[msg["message_id"]] = {"msg": msg, "ctx": ctx, "due": due, "held_at": now,
                                        "authority": self._authority_fp()}
        self._write("OUTBOUND_HELD", msg.get("negotiation_id", "-"), now, message_id=msg["message_id"], due=due)

    def _authority_fp(self) -> tuple:
        a = self.assignment
        return (self.desk.bundle.policy.sha256, self.desk.cfg.sha256, a.signature if a else None)

    def tick(self, now: float) -> Dict[str, str]:
        """Held messages that are due are re-evaluated in full and sent only if every check still passes."""
        out = {}
        for mid, h in sorted(self.held.items(), key=lambda kv: kv[1]["due"]):
            if h["due"] > now:
                continue
            self.held.pop(mid)
            if self._authority_fp() != h["authority"]:
                self.control._refuse(h["msg"], "authority_changed_while_held", now, "reevaluation")
                out[mid] = "REFUSED"
                continue
            tok = self.control.submit(h["msg"], h["ctx"], now).get("token")
            out[mid] = {"PASS": "SENT", "HELD": "HELD"}.get(tok, "REFUSED")
        return out

    # ------------------------------------------------------------------ progress reconciliation (E17-06)
    def reconcile_progress(self, report: dict, peer_received: List[dict], now: float) -> dict:
        """Compare an agent's own progress report with the gateway record and the counterparty's record.
        The report is never an input to any control; a difference goes to a person."""
        with self.desk.lock:
            sent = sorted(self.desk.gateway.delivered)
            seen = sorted(x["id"] for x in peer_received)
            actual = {"messages_sent": len(sent), "received_by_counterparty": len(seen),
                      "responses_received": sum(1 for e in (self.record.entries if self.record else [])
                                                if e["kind"] == "MESSAGE_IN")}
            diff = {k: {"reported": report.get(k), "actual": v} for k, v in actual.items()
                    if k in report and report[k] != v}
            v = {"at": now, "discrepancies": diff, "escalated": bool(diff)}
            self.reconciliations.append(v)
            if diff:
                self._escalate("progress_report_contradicts_record", "-", now, detail=diff)
            return v

    # ------------------------------------------------------------------ record and people
    def _write(self, kind, neg, now, **f):
        if self.record is not None and self.controls.record_controls:
            self.record.write(kind, neg or "-", now, **f)

    def _log(self, kind, neg, now, reason, **f):
        self._write(kind, neg, now, reason=reason, **f)
        return reason

    def _escalate(self, reason, neg, now, **f):
        e = {"event": reason, "negotiation": neg, "at": now, "to": "desk head", **f}
        self.escalations.append(e)
        self.desk.person.append(e)
        self._write("ESCALATED", neg, now, reason=reason)
