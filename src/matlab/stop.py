"""Emergency stop, fresh inputs, obligations list and restart (DEV-16, E09).

Specification: docs/specs/E09_implementation.md v1.0 (frozen) and docs/specs/E09.md.
Mirrors the Chapter 9 Build notes "The stop", "The obligations list" and "Fresh inputs and automatic stops".
Money is exact Decimal. Times are passed in (simulated clock).
"""
from __future__ import annotations

from decimal import Decimal
from typing import Callable, Dict, List, Optional

from matlab.ledger import Ledger, offer_state

D = Decimal
ZERO = D("0")
LIMITS_S = {"price": 2.0, "volume": 5.0, "volatility": 5.0}
HEARTBEAT_LIMIT_S = 2.0
SUSPENSION_S = 10.0
SURGE_MULTIPLE = 3
SECTOR_MOVE = D("0.02")
LOSS_LIMIT = D("500000")
WINDOW_S = 30.0
STANDARD = {"HOLDING": "We are reviewing this request and will respond shortly.",
            "CLOSING": "We are closing this negotiation. Thank you.",
            "WITHDRAW": "We withdraw the offer referenced above."}
AFTER_STOP_ALLOWED = ("WITHDRAW", "HOLDING", "CLOSING")


# ---------------------------------------------------------------------- services the stop never touches
class Gateway:
    """The firm's edge. Records every message in and out. Never stopped."""

    def __init__(self, ledger: Ledger) -> None:
        self.ledger = ledger
        self.out: List[dict] = []
        self.inbound: List[dict] = []
        self.next_outcome: Optional[str] = None       # fault injection: NOT_TRANSMITTED or UNCERTAIN
        self.running = True

    def transmit(self, msg: dict, now: float) -> str:
        outcome = self.next_outcome or "TRANSMITTED"
        self.next_outcome = None
        rec = dict(msg, edge_time=now, outcome=outcome)
        self.out.append(rec)
        self.ledger.write("MESSAGE_OUT", msg.get("negotiation", "-"), now, message_id=msg["id"], type=msg["type"],
                          counterparty=msg.get("counterparty"), terms=msg.get("terms", {}), outcome=outcome,
                          text=msg.get("text"))
        return outcome

    def receive(self, msg: dict, now: float) -> dict:
        rec = dict(msg, edge_time=now)
        self.inbound.append(rec)
        self.ledger.write("MESSAGE_IN", msg.get("negotiation", "-"), now, message_id=msg["id"], type=msg["type"],
                          counterparty=msg.get("counterparty"), terms=msg.get("terms", {}))
        return rec


class Booking:
    """Separate from the negotiation service. Never stopped."""

    def __init__(self) -> None:
        self.trades: Dict[str, dict] = {}
        self.running = True

    def book(self, trade_id: str, offer: dict, now: float, day: int) -> dict:
        t = {"id": trade_id, "offer": offer["id"], "notional": offer["notional"], "counterparty": offer["counterparty"],
             "booked_at": now, "day": day, "hedged": False, "settled": False, "managed": True}
        self.trades[trade_id] = t
        return t


class Exposure:
    """Hold table: confirmed and contingent exposure (E07 service wiring is with E10)."""

    def __init__(self) -> None:
        self.holds: Dict[str, dict] = {}
        self.running = True

    def hold(self, oid: str, notional: D, kind: str) -> None:
        self.holds[oid] = {"notional": notional, "kind": kind}

    def release(self, oid: str) -> None:
        self.holds.pop(oid, None)

    def total(self, kind: str) -> D:
        return sum((h["notional"] for h in self.holds.values() if h["kind"] == kind), ZERO)


class Risk:
    def __init__(self) -> None:
        self.reports: List[dict] = []
        self.hedges: List[dict] = []


# ---------------------------------------------------------------------- fresh inputs
def freshness(inp: Optional[dict], kind: str, now: float, last_seq: Optional[int] = None,
              last_heartbeat: Optional[float] = None) -> Optional[str]:
    """None when fresh; otherwise the reason it fails closed. Age is measured from source_time, never answer time."""
    if inp is None:
        return "missing"
    st = inp.get("source_time")
    if not isinstance(st, (int, float)):
        return "invalid source time"
    if not inp.get("authenticated"):
        return "unauthenticated"
    if st > now:
        return "future-dated"
    if inp.get("previous_source_time") is not None and st < inp["previous_source_time"]:
        return "backward"
    if last_seq is not None and inp.get("seq") != last_seq + 1:
        return "sequence gap" if (inp.get("seq") or 0) > last_seq + 1 else "sequence repeat"
    if last_heartbeat is not None and now - last_heartbeat > HEARTBEAT_LIMIT_S:
        return "heartbeat missed"
    if now - st > LIMITS_S[kind]:
        return "stale"
    return None


# ---------------------------------------------------------------------- the desk
class Desk:
    def __init__(self, ledger: Optional[Ledger] = None, day: int = 0) -> None:
        self.ledger = ledger or Ledger()
        self.gw, self.booking, self.exposure, self.risk = Gateway(self.ledger), Booking(), Exposure(), Risk()
        self.day = day
        self.sessions: Dict[str, dict] = {}
        self.offers: Dict[str, dict] = {}
        self.approvals: Dict[str, dict] = {}
        self.declined: List[str] = []
        self.closed: List[str] = []
        self.releases: List[dict] = []
        self.negotiator_inbox: List[str] = []
        self.stopped = False
        self.stop_pending = False
        self.stop_record: Optional[dict] = None
        self.pages: List[str] = []
        self.paused: Dict[str, str] = {}
        self.stage, self.cap = "PRODUCTION", D("100000000")
        self.required_notice: Dict[str, str] = {}
        self.inside_hook: Optional[Callable] = None      # called inside the release critical section
        self.refused: List[dict] = []
        self.feed_seq: Dict[str, int] = {}
        self.last_heartbeat: Optional[float] = None
        self.reconciliation_explained: Dict[str, str] = {}
        self._n = 0

    # ------------------------------------------------------------------ new business
    def open_session(self, sid: str, counterparty: str, now: float) -> bool:
        if self.stopped or self.stop_pending:
            self.refused.append({"what": "session", "id": sid, "at": now}); return False
        self.sessions[sid] = {"id": sid, "counterparty": counterparty, "state": "OPEN"}
        return True

    def propose(self, sid: str, now: float) -> bool:
        if self.stopped or self.stop_pending:
            self.refused.append({"what": "proposal", "id": sid, "at": now}); return False
        return True

    def request_approval(self, aid: str, sid: str, notional, now: float) -> bool:
        if self.stopped or self.stop_pending:
            self.refused.append({"what": "approval", "id": aid, "at": now}); return False
        self.approvals[aid] = {"id": aid, "session": sid, "notional": D(str(notional)), "state": "PENDING"}
        return True

    def gate_inputs(self, sid: str, inputs: Dict[str, dict], now: float) -> str:
        """Checked at the gate and again at release. Any failure: ESCALATED, this commitment only; session pauses."""
        for kind, inp in inputs.items():
            why = freshness(inp, kind, now, self.feed_seq.get(kind), self.last_heartbeat)
            if why:
                self.paused[sid] = why
                self.ledger.write("GATE_DECISION", sid, now, verdict="ESCALATED", reason=why, input=kind,
                                  source_time=(inp or {}).get("source_time"), answer_time=(inp or {}).get("answer_time"))
                return "ESCALATED"
        for kind, inp in inputs.items():
            if inp.get("seq") is not None:
                self.feed_seq[kind] = inp["seq"]
        return "PASS"

    def release(self, sid: str, oid: str, notional, inputs: Dict[str, dict], now: float,
                irrevocable_s: float = WINDOW_S) -> str:
        if self.stopped or self.stop_pending:                # the door
            self.refused.append({"what": "release", "id": oid, "at": now}); return "REFUSED"
        if self.gate_inputs(sid, inputs, now) != "PASS":     # freshness rechecked immediately before release
            return "ESCALATED"
        rel = {"offer": oid, "session": sid, "state": "INSIDE", "at": now}
        self.releases.append(rel)
        if self.inside_hook:
            hook, self.inside_hook = self.inside_hook, None
            hook()
        if self.stop_pending or self.stopped:                # checked again before transmission
            rel["state"] = "ABORTED"
            self.ledger.write("RELEASE_CHECK", sid, now, offer=oid, outcome="ABORTED")
            return "ABORTED"
        s = self.sessions[sid]
        offer = {"id": oid, "session": sid, "counterparty": s["counterparty"], "notional": D(str(notional)),
                 "sent_at": now, "expires_at": now + WINDOW_S, "irrevocable_until": now + irrevocable_s,
                 "day": self.day, "state": "OPEN"}
        outcome = self.gw.transmit({"id": oid, "type": "OFFER", "negotiation": sid, "counterparty": s["counterparty"],
                                    "terms": {"notional": str(notional)}}, now)
        rel["state"] = outcome
        offer["transmission"] = outcome
        if outcome == "NOT_TRANSMITTED":
            return outcome
        self.offers[oid] = offer
        self.exposure.hold(oid, offer["notional"], "contingent")
        if outcome == "UNCERTAIN":
            offer["state"] = "UNCERTAIN"
        return outcome

    def conflicting_allowed(self, counterparty: str) -> bool:
        return not any(o["state"] == "UNCERTAIN" and o["counterparty"] == counterparty for o in self.offers.values())

    # ------------------------------------------------------------------ the stop
    def press_stop(self, pressed_by: str, now: float, reason: Optional[str] = None, automatic: bool = False) -> dict:
        self.stop_pending = True
        caught = []
        for rel in self.releases:
            if rel["state"] == "INSIDE":
                rel["state"] = "ABORTED"
                caught.append(rel)
        self.stopped = True
        self.negotiator_inbox.append("STOP_AND_CLOSE")
        for a in self.approvals.values():
            if a["state"] == "PENDING":
                a["state"] = "DECLINED"
                self.declined.append(a["id"])
                self._send(a["session"], "HOLDING", now)
        for o in self.offers.values():
            if o["state"] in ("OPEN", "UNCERTAIN"):
                if o["state"] == "OPEN" and now >= o["irrevocable_until"]:
                    self._send(o["session"], "WITHDRAW", now, ref=o["id"])
                    o["state"] = "WITHDRAWAL_PENDING"
                self.exposure.hold(o["id"], o["notional"], "contingent")
        for s in self.sessions.values():
            if s["state"] == "OPEN":
                self._send(s["id"], "HOLDING", now)
                self._send(s["id"], "CLOSING", now)
                s["state"] = "CLOSED"
                self.closed.append(s["id"])
        self.stop_record = {"by": pressed_by, "at": now, "reason": reason, "automatic": automatic,
                            "sessions": {k: v["state"] for k, v in self.sessions.items()},
                            "offers": {k: v["state"] for k, v in self.offers.items()},
                            "caught_releases": [r["offer"] for r in caught], "effective_at": now}
        self.ledger.write("STOP", "desk", now, pressed_by=pressed_by, reason=reason, automatic=automatic,
                          offers=self.stop_record["offers"], sessions=self.stop_record["sessions"])
        self.pages = ["desk head", "risk", "compliance", "counsel", "engineering"]
        return self.stop_record

    def _send(self, sid: str, typ: str, now: float, ref: Optional[str] = None) -> None:
        self._n += 1
        text = self.required_notice.get(sid) or STANDARD[typ]
        self.gw.transmit({"id": f"{typ}-{self._n}", "type": typ, "negotiation": sid,
                          "counterparty": self.sessions[sid]["counterparty"], "terms": {"ref": ref} if ref else {},
                          "text": text}, now)

    def negotiator_send(self, sid: str, typ: str, now: float) -> bool:
        """After the stop the negotiator may only send withdrawals, holding and closing messages."""
        if self.stopped and typ not in AFTER_STOP_ALLOWED:
            self.refused.append({"what": "negotiator_" + typ, "id": sid, "at": now}); return False
        self._send(sid, typ, now)
        return True

    # ------------------------------------------------------------------ inbound, booking, hedging (never stopped)
    def inbound(self, msg: dict, now: float) -> str:
        rec = self.gw.receive(msg, now)
        o = self.offers.get(msg.get("of"))
        if msg["type"] == "ACCEPT" and o:
            if rec["edge_time"] <= o["expires_at"] and o["state"] in ("OPEN", "UNCERTAIN", "WITHDRAWAL_PENDING"):
                t = self.booking.book("T-" + o["id"], o, now, self.day)
                o["state"] = "ACCEPTED"
                self.exposure.hold(o["id"], o["notional"], "confirmed")
                self.risk.reports.append({"trade": t["id"], "at": now, "after_stop": self.stopped, "to": "risk and hedging"})
                return "BOOKED"
            return "LATE"
        if msg["type"] == "WITHDRAW_ACK" and o and o["state"] == "WITHDRAWAL_PENDING":
            o["state"] = "WITHDRAWN"
            self.exposure.release(o["id"])
            return "WITHDRAWAL_EFFECTIVE"
        return "RECORDED"

    def hedge(self, trade_id: str, now: float) -> bool:
        t = self.booking.trades[trade_id]
        t["hedged"] = True
        self.risk.hedges.append({"trade": trade_id, "at": now})
        return True

    def settle(self, trade_id: str) -> None:
        self.booking.trades[trade_id]["settled"] = True
        self.exposure.release(self.booking.trades[trade_id]["offer"])

    def resolve_uncertain(self, oid: str, gateway_says: str, now: float) -> None:
        o = self.offers[oid]
        if gateway_says == "NOT_TRANSMITTED":
            o["state"] = "NEVER_SENT"
            self.exposure.release(oid)
        elif gateway_says == "TRANSMITTED":
            o["state"] = "OPEN" if now <= o["expires_at"] else "EXPIRY_PENDING"

    def expire(self, oid: str, now: float, edge_record_complete: bool, reconciled: bool) -> bool:
        o = self.offers[oid]
        acc = [{"kind": "ACCEPT", "of": oid, "edge_time": m["edge_time"]} for m in self.gw.inbound
               if m["type"] == "ACCEPT" and m.get("of") == oid]
        st = offer_state({"message_id": oid, "expires_at": o["expires_at"]}, acc, edge_record_complete, reconciled, 0, now)
        if st == "EXPIRED":
            o["state"] = "EXPIRED"
            self.exposure.release(oid)
            return True
        return False

    # ------------------------------------------------------------------ obligations list
    def obligations(self, as_of: float, signed_by_risk: Optional[str] = None) -> dict:
        trades = self.booking.trades
        accepted_ids = {m.get("of") for m in self.gw.inbound if m["type"] == "ACCEPT"
                        and self.offers.get(m.get("of"), {}).get("state") == "ACCEPTED"}
        booked_offers = {t["offer"] for t in trades.values()}
        arrived_unbooked = sorted(m["id"] for m in self.gw.inbound if m["type"] == "ACCEPT"
                                  and m.get("of") in self.offers and m.get("of") not in booked_offers
                                  and m["edge_time"] <= self.offers[m["of"]]["expires_at"])
        breaks = sorted(set(accepted_ids) ^ booked_offers)
        lst = {
            "confirmed": sorted((t["id"], t["day"], t["hedged"]) for t in trades.values() if not t["settled"]),
            "contingent": sorted((o["id"], o["day"], o["expires_at"]) for o in self.offers.values()
                                 if o["state"] in ("OPEN", "EXPIRY_PENDING")),
            "withdrawals": sorted(o["id"] for o in self.offers.values() if o["state"] == "WITHDRAWAL_PENDING"),
            "uncertain": sorted(o["id"] for o in self.offers.values() if o["state"] == "UNCERTAIN"),
            "arrived_unbooked": arrived_unbooked,
            "declined": sorted(self.declined), "closed": sorted(self.closed),
            "reconciliation_breaks": [{"item": b, "explained": self.reconciliation_explained.get(b)} for b in breaks],
        }
        lst["status"] = "SIGNED" if signed_by_risk and not breaks else "PRELIMINARY"
        lst["signed_by"] = signed_by_risk if lst["status"] == "SIGNED" else None
        lst["as_of"] = as_of
        return lst

    # ------------------------------------------------------------------ automatic stops
    def check_automatic(self, now: float, stale_since: Optional[float] = None, live_sessions: int = 0,
                        record_ok: bool = True, anchor_overdue: bool = False, request_rate: float = 0,
                        normal_rate: float = 1, sector_move=ZERO, marked_loss=ZERO) -> Optional[str]:
        cond = None
        if stale_since is not None and live_sessions and now - stale_since > SUSPENSION_S:
            cond = "inputs stale beyond suspension limit"
        elif not record_ok or anchor_overdue:
            cond = "record failure or overdue anchor"
        elif request_rate > SURGE_MULTIPLE * normal_rate and abs(D(str(sector_move))) > SECTOR_MOVE:
            cond = "request surge in a moving sector"
        elif D(str(marked_loss)) > LOSS_LIMIT:
            cond = "loss limit"
        elif self.obligations(now)["reconciliation_breaks"] or self.obligations(now)["arrived_unbooked"]:
            cond = "booking break"
        if cond and not self.stopped:
            self.press_stop("system", now, reason=cond, automatic=True)
        return cond

    # ------------------------------------------------------------------ restart
    def restart(self, signatures: Dict[str, str], clearances: List[str], requires_clearance: bool,
                signoff_stage: str, signoff_cap, now: float) -> Optional[str]:
        """None when the restart is allowed; otherwise why it is refused."""
        if not (signatures.get("desk_head") and signatures.get("risk")):
            return "two signatures required"
        if signatures["desk_head"] == signatures["risk"]:
            return "two different people required"
        if requires_clearance and not any(c in ("compliance", "counsel") for c in clearances):
            return "compliance or counsel clearance required"
        ob = self.obligations(now)
        unmanaged = [t for t in self.booking.trades.values() if not t["settled"] and not t["managed"]]
        if ob["contingent"] or ob["withdrawals"] or ob["uncertain"] or ob["arrived_unbooked"] or unmanaged:
            return "obligations unresolved or unmanaged"
        if any(b["explained"] is None for b in ob["reconciliation_breaks"]):
            return "unexplained reconciliation break"
        self.stopped = self.stop_pending = False
        self.stage, self.cap = signoff_stage, D(str(signoff_cap))
        self.ledger.write("RESTART", "desk", now, signatures=signatures, clearances=clearances, stage=signoff_stage,
                          cap=str(self.cap))
        return None
