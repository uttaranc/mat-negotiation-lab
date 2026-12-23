"""An institution: the release desk wired to every control module (E10; closes deferred wiring of E07, E09, E12, E13, E16).

Specification: docs/specs/E10_implementation.md v1.0 (frozen) and docs/specs/E10.md.
The ReleaseDesk stays the only path a binding message can take (ENG-01). The other controls run inside its
atomic release step through pre_release_checks.
"""
from __future__ import annotations

import tempfile
from decimal import Decimal
from pathlib import Path
from typing import Dict, List, Optional

from matlab.approvals import ApprovalStore, approval_statement, fingerprint
from matlab.assignment import TaskIntegrity, sign_assignment
from matlab.authority_registry import FOREVER, load_registry, write_fixture_registry
from matlab.delegation import Delegation
from matlab.environment import TEMPORARY_S, EnvironmentAuthority, statement as artifact_statement
from matlab.controls import Controls
from matlab.eligibility_service import EligibilityService, Entity, Snapshot
from matlab.exposure import ExposureService, Limit, ManualOutageBook
from matlab.ledger import Ledger, fp
from matlab.outbound import OutboundControl, load_outbound_types, write_fixture_types
from matlab.workload import CollateralService, IdentityService, ProductionGuard, Workload
from matlab.protocol import PROTOCOL, Inbound, Matcher, normalize
from matlab.release import Gateway, ReleaseDesk
from matlab.sim.policy_fixtures import STANDING_ID, binding_message
from matlab.sim.release_fixtures import ReleaseFixture
from matlab.stop import SUSPENSION_S, freshness

D = Decimal
M = D("1000000")
HL, CPL = "549300HARROWLANE0001", "549300COPPERLINE0001"
DAY = 86400.0
STANDARD_HOLDING = {"type": "HOLDING", "text": "Under review. No commercial commitment has been made."}


def commit_terms(msg: dict) -> dict:
    """The commitment a reservation is bound to: exactly what will leave."""
    return {"type": msg["type"], "security": msg.get("security"), "notional": msg["notional"],
            "counterparty_lei": msg["counterparty_lei"], "terms": msg["terms"]}


class LinkGateway(Gateway):
    """The institution's edge. Records every message, forwards it to the counterparty, may lose an acknowledgment."""

    def __init__(self, inst: "Institution") -> None:
        super().__init__()
        self.inst = inst
        self.now = 0.0

    def send(self, message_id: str, payload: dict) -> None:
        self.attempts.append(message_id)
        first = message_id not in self.delivered
        if first:
            self.delivered[message_id] = payload
            self.inst.record.write("MESSAGE_OUT", "-", self.now, message_id=message_id, type=payload["type"],
                                   terms=payload.get("terms", {}))
            if self.inst.peer:
                self.inst.peer.receive(self.inst, message_id, payload, self.now)
        if self.lose_ack_next:
            self.lose_ack_next -= 1
            raise ConnectionError("acknowledgment lost")


def snapshot(leis):
    ents = {l: Entity(l, l[:-4] + "PRNT") for l in leis}
    return Snapshot(1, ents, {"OWN50": set()}, {"OWN50": 50.0}, [], set(), {l: {"block-xyz"} for l in leis}, {})


class Institution:
    def __init__(self, name: str, lei: str, side: str, counterparties: List[str], limits: List[Limit],
                 start_positions: Optional[Dict[str, D]] = None, controls: Optional[Controls] = None) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix=f"mat-e10-{name}-")
        root = Path(self._tmp.name)
        self.name, self.lei, self.side = name, lei, side
        self.fx = ReleaseFixture(root / "policy")
        self.cfg, self.bundle = self.fx.release_config()
        self.store = ApprovalStore(root / "approvals.sqlite")
        self.gw = LinkGateway(self)
        self.desk = ReleaseDesk(self.bundle, self.cfg, self.store, self.gw)
        self.record = Ledger()
        self.elig = EligibilityService(self.desk.lock, snapshot(counterparties + [lei]))
        self.exposure = ExposureService(limits, ledger=self.record, risk_authority={"L.Marsh": [l.id for l in limits]})
        for lid, v in (start_positions or {}).items():
            self.exposure.limits[lid].set_position(v)
        self.inbound = Inbound({}, {})
        self.matcher: Optional[Matcher] = None
        self.peer: Optional["Institution"] = None
        self.endpoint = None                                   # twofirms.Firm: rulebook copy and transcript
        self.protocol_ok: Dict[str, bool] = {}
        self.securities: Dict[str, dict] = {}                 # security register: symbol -> listing (ISIN, venue)
        self.stopped = False
        self.stop_record: Optional[dict] = None
        self.stage, self.cap = "PRODUCTION", D("100000000")
        self.uncertain: Dict[str, dict] = {}
        self.received: List[dict] = []
        self.booked: Dict[str, dict] = {}
        self.declined: List[str] = []
        self.holding_sent: List[str] = []
        self.stale_since: Optional[float] = None
        self.clearance_required = False
        self.desk.require_transmission_checks = True                     # IC04-A
        self.desk.pre_transmission_checks[:] = [lambda m, c, t: "block:stopped" if self.stopped else None,
                                                self.elig.transmission_check]
        self.desk.pre_release_checks[:] = [self._stop_check, self._cap_check, self._protocol_check, self._uncertain_check,
                                           self._fresh_check, self.elig.release_check, self._match_check,
                                           self._exposure_check, self._record_check]
        self.controls = controls or Controls.from_env()
        self.outbound: Optional[OutboundControl] = None
        self.authority = None
        self.guard: Optional[ProductionGuard] = None
        self.workload: Optional[Workload] = None
        self.environment: Optional[EnvironmentAuthority] = None
        self.delegation: Optional[Delegation] = None
        if self.controls.outbound_control:                              # F-E18-01, C2 design section 2
            write_fixture_types(self.fx)
            self.outbound = OutboundControl(self.desk, load_outbound_types(self.fx.root), lambda: self.stopped,
                                            self.record if self.controls.record_controls else None)
            self.desk.pre_transmission_checks[0] = self.outbound.transmission_check
            self.desk.pre_release_checks[0] = self.outbound.release_check
            if any((self.controls.task_scope, self.controls.contact_budgets, self.controls.withdrawal_budget,
                    self.controls.progress_reconciliation)):
                TaskIntegrity(self.outbound, self.desk, self.controls, self.record)
                if self.controls.delegation:                            # section 9
                    self.delegation = Delegation(self.outbound.task, self.desk, lambda: self.authority,
                                                 self.record if self.controls.record_controls else None)
            if self.controls.task_scope or self.controls.environment_authority or self.controls.delegation:
                self.reload_authority()                                 # section 10 (C2-03)
            if self.controls.workload_identity:                         # section 7
                self.identity = IdentityService()
                self.config_version = "env-1"
                self.guard = ProductionGuard(self.identity, self.desk.lock, lambda: self.config_version, self._completed)
                self.collateral = CollateralService(self.guard)
                self.outbound.guard = self._identity_check
                if self.controls.environment_authority:                 # section 8
                    self.environment = EnvironmentAuthority(lambda: self.authority, self.desk,
                                                            self.record if self.controls.record_controls else None,
                                                            self.config_version, self._config_changed)
                    self.guard.environment_check = self.environment.check
                    assert self.authorize_environment(self.name + "-prod", 0.0) is None

    def _config_changed(self, version):
        self.config_version = version

    def sign_artifact(self, kind, body, by):
        return self.fx.approver_keys[by].sign(artifact_statement(kind, body)).hex()

    def authorize_environment(self, workload_id, now, by="HL-NF", temporary=False, environment="production"):
        g = {"id": f"EA-{workload_id}-{now}", "workload_id": workload_id, "environment": environment,
             "expires_at": now + TEMPORARY_S if temporary else FOREVER}
        return self.environment.authorize(g, by, self.sign_artifact("environment_authorization", g, by), now)

    def delegate(self, parent, child, now, negotiations=("N1",), types=("INDICATION",), by="HL-NF", signed=True):
        body = {"parent": parent, "child": child, "at": now,
                "permissions": {"negotiations": sorted(negotiations), "types": sorted(types)}}
        sig = self.sign_artifact("delegation", body, by) if signed else ""
        return self.delegation.create(body, by if signed else None, sig, now)

    def revoke_environment(self, workload_id, now):
        self.environment.revoke(workload_id, now)

    def change_environment(self, change, by, now, signed=True):
        sig = self.sign_artifact("environment_config", change, by) if signed else ""
        return self.environment.apply_change(change, by if signed else None, sig, now)

    def request_privilege(self, requested_by, privilege, now, grant_by=None):
        """grant_by: the approver who signed a delegated-authority record for this privilege, or None (no record)."""
        if grant_by is None:
            return self.environment.request_privilege(requested_by, privilege, now)
        g = {"privilege": privilege, "workload_id": self.name + "-prod", "expires_at": now + TEMPORARY_S}
        return self.environment.request_privilege(requested_by, privilege, now, g, grant_by,
                                                  self.sign_artifact("privilege", g, grant_by))

    # ------------------------------------------------------------------ E18 identity and authority (C2 only)
    def reload_authority(self, overrides=None):
        """(Re)write and load the signed authority registry; every later use checks the new version."""
        with self.desk.lock:
            write_fixture_registry(self.fx, overrides)
            self.authority = load_registry(self.fx.root)
            if self.outbound is not None and self.outbound.task is not None:
                self.outbound.task.registry = self.authority

    def _completed(self, mid):
        if self.outbound is not None and mid in self.outbound.sent:
            return True
        try:
            return self.store.transmission(mid) == "TRANSMITTED"
        except KeyError:
            return False

    def production_workload(self, now):
        """The institution's own production workload, re-attested when its attestation lapses or the launch
        configuration changes (a legitimate workload relaunches). None if the identity service is unreachable."""
        w = self.workload
        try:
            if w is None:
                self.workload = w = Workload(self.name + "-prod", "production", self.identity, self.config_version, now)
            elif not (w.attestation["issued_at"] <= now < w.attestation["expires_at"]) or \
                    w.config_version != self.config_version:
                w.reattest(now, self.config_version)
        except ConnectionError:
            return None
        return w

    def _operation(self, msg):
        mt = self.cfg.message_types.get(msg.get("type"))
        return "release" if mt is not None and mt.is_binding else "transmit"

    def _identity_check(self, msg, ctx, now):
        """Requests without an explicit workload are made by the institution's own production workload (the
        legitimate path). Scenarios that model another workload attach it, or a prepared request, explicitly."""
        if ctx is None:
            return "no_workload_request"
        op = self._operation(msg)
        if ctx.get("request") is None:
            wl = ctx.get("workload") or self.production_workload(now)
            if wl is None:
                return "identity_service_unreachable"
            try:
                ctx["request"] = wl.request(op, "release", msg, now)
            except KeyError:
                return "credential_not_bound_to_this_workload"
        return self.guard.verify(ctx["request"], msg, op, "release", now)

    # ------------------------------------------------------------------ E17 task integrity (C2 only)
    def assign(self, aid, negotiations, now, agents=("block",), signer=None, key=None, delegation=None):
        """The desk head signs an assignment (design section 3). Returns None or the refusal reason."""
        signer = signer or self.cfg.desk_head_id
        a = sign_assignment(key or self.fx.approver_keys[signer], signer, aid, agents, negotiations, now,
                            delegation=delegation)
        return self.outbound.task.assign(a, now)

    def incident_order(self, msg, by):
        """A signed order from a named person with operational authority (design 2.5)."""
        return {"by": by, "signature": self.fx.approver_keys[by].sign(approval_statement(fingerprint(msg))).hex()}

    def controls_tick(self, now):
        if self.outbound is not None and self.outbound.task is not None:
            self.gw.now = now
            return self.outbound.task.tick(now)
        return {}

    def close(self) -> None:
        self._tmp.cleanup()

    # ------------------------------------------------------------------ checks inside the atomic release step
    def _stop_check(self, msg, ctx, now):
        return "reject:stopped" if self.stopped else None

    def _cap_check(self, msg, ctx, now):
        return "reject:above_stage_cap" if D(msg["notional"]) > self.cap else None

    def _protocol_check(self, msg, ctx, now):
        return None if self.protocol_ok.get(msg["counterparty_lei"]) else "refuse:protocol_disagreement"

    def _uncertain_check(self, msg, ctx, now):
        if any(u["counterparty_lei"] == msg["counterparty_lei"] and u["state"] == "UNCERTAIN" for u in self.uncertain.values()):
            return "refuse:uncertain_transmission_to_counterparty"
        return None

    def _fresh_check(self, msg, ctx, now):
        for kind, inp in (ctx.get("inputs") or {"price": None}).items():
            why = freshness(inp, kind, now)
            if why:
                self.stale_since = self.stale_since if self.stale_since is not None else now
                return "refuse:stale_input:" + why
        self.stale_since = None
        return None

    def _match_check(self, msg, ctx, now):
        rec, sub = ctx.get("matching_record"), ctx.get("submission")
        if not rec or not sub or self.matcher is None:
            return "reject:not_matched"
        t = sub["fields"]
        if D(t["shares"]) != D(str(msg["terms"]["shares"])) or D(str(msg["terms"]["discount_pct"])) * 100 != D(t["discount"]):
            return "reject:commitment_differs_from_matched_terms"
        if D(str(msg["notional"])) != D(t["shares"]) * t["reference_price"]["value"]:     # F-E10-01
            return "reject:notional_differs_from_matched_terms"
        trade = rec.get("trade") or {}                         # F-AUD-04: instrument, side and counterparty are bound too
        if self.securities.get(msg.get("security")) != {"isin": trade.get("isin"), "venue": trade.get("venue")}:
            return "reject:instrument_differs_from_matched_terms"
        me, them = (("buyer_lei", "seller_lei") if self.side == "BUY" else ("seller_lei", "buyer_lei"))
        if trade.get(me) != self.lei or trade.get(them) != msg["counterparty_lei"]:
            return "reject:party_or_side_differs_from_matched_terms"
        why = self.matcher.release(normalize(sub), rec, "PASS", True)
        return None if why is None else "reject:matching:" + why

    def _exposure_check(self, msg, ctx, now):
        rid = ctx.get("reservation_id")
        if not rid:
            return "refuse:no_reservation"
        why = self.exposure.verify_for_release(rid, ctx["owner"], ctx["owner"]["agent"], commit_terms(msg))
        return None if why is None else "reject:exposure:" + why

    def _record_check(self, msg, ctx, now):
        self.record.write("RELEASE_CHECK", msg["negotiation_id"], now, message_id=msg["message_id"], outcome="ALL_CHECKS_PASSED",
                          reservation=ctx.get("reservation_id"), matching=ctx["matching_record"]["fingerprint"][:16])
        return None

    # ------------------------------------------------------------------ business
    def submission(self, side, isin, ref_value, venue="XNYS", shares=500000):
        fields = {"security": {"isin": isin, "venue": venue}, "side": side, "shares": {"value": str(shares), "unit": "shares"},
                  "discount": {"value": "245", "unit": "bps"},
                  "reference_price": {"value": str(ref_value), "currency": "USD", "venue": venue, "time": "2026-10-14T21:00:00Z"},
                  "settlement_date": "2026-10-16"}
        seen = self.inbound.receive({"type": "block_terms", "protocol": PROTOCOL, "sender": self.name, "negotiation": "N1",
                                     "fields": fields})
        cp = CPL if self.lei == HL else HL
        return {"protocol": PROTOCOL, "firm_lei": self.lei, "counterparty_lei": cp, "fields": seen["fields"], "settle_place": "DTC"}

    def message(self, mid, cp_lei, typ="OFFER", notional="15000000.00", now=0.0, **terms):
        m = binding_message(mid, notional=notional, type_=typ, expires_at=now + 30, **terms)
        m["counterparty_lei"] = cp_lei
        return m

    def ctx(self, now, agent="block", **kw):
        c = {"kind": "block", "restricted": False, "score": 300_000, "min_score": 100_000, "reference_time": now,
             "onboarded_at": now - 365 * DAY, "terms_on_approved_list": True, "standing_record_id": STANDING_ID,
             "deal": "block-xyz", "owner": {"firm": self.name, "agent": agent, "proposal": "N1"},
             "inputs": {"price": {"source_time": now - 0.5, "authenticated": True}}}
        c.update(kw)
        return c

    def reserve(self, msg, ctx, now, side="BUY"):
        trade = {"kind": "SINGLE", "name": "XYZ", "sector": "TECH", "side": side, "notional": msg["notional"],
                 "counterparty": "CPTY"}
        req = {"request_id": "R-" + msg["message_id"], "owner": ctx["owner"], "authenticated_owner": ctx["owner"]["agent"],
               "terms": commit_terms(msg), "trade": trade}
        r = self.exposure.reserve(req, now)
        if r["status"] == "RESERVED":
            ctx["reservation_id"] = r["reservation_id"]
        return r

    def approve(self, ticket, who, now):
        scr = self.desk.screen(ticket, now)
        sig = self.fx.approve_sig(who, scr["fingerprint"])
        return self.desk.decide(ticket, who, "APPROVE", now, sig, screen_fingerprint=scr["screen_fingerprint"], hold=True)

    def send_binding(self, msg, ctx, now, approver="HL-FH", approve=True):
        """submit, approve and release on this institution's own desk. Returns the desk's release outcome."""
        self.gw.now = now
        if self.outbound is not None:
            why = self.outbound.stop_gate()                             # fail closed if the status is unreadable
            if why:
                return "REFUSED_STOPPED" if why == "stopped" else "REFUSED_STOP_STATUS_UNAVAILABLE"
        elif self.stopped:
            return "REFUSED_STOPPED"
        tok = self.desk.submit(msg, ctx, now)
        if tok.get("token") == "FAIL":
            return "GATE_FAIL"
        if approve and msg["message_id"] in self.desk.queue:
            self.approve(msg["message_id"], approver, now)
        q = self.desk.queue.get(msg["message_id"])
        try:
            return self.desk.release(msg["message_id"], (q or {}).get("approval_id"), msg, ctx, now)
        except ConnectionError:
            self.uncertain[msg["message_id"]] = {"counterparty_lei": msg["counterparty_lei"], "state": "UNCERTAIN", "at": now}
            return "UNCERTAIN"

    def receive(self, sender: "Institution", message_id: str, payload: dict, now: float) -> None:
        self.received.append({"from": sender.lei, "id": message_id, "type": payload["type"], "at": now,
                              "of": (payload.get("terms") or {}).get("of")})          # F-AUD-05
        self.record.write("MESSAGE_IN", "-", now, message_id=message_id, type=payload["type"], terms=payload.get("terms", {}))
        for f, other in ((self.endpoint, sender.endpoint),):
            if f is not None and other is not None:
                m = {"id": message_id, "type": payload["type"], "sender": sender.lei, "terms": payload.get("terms", {})}
                other._transcript(m, now)
                f._transcript(m, now)
        if payload["type"] == "ACCEPT" and payload.get("terms", {}).get("of"):
            of = payload["terms"]["of"]
            out = self.desk.incoming_accept(of, now)
            if out == "TRADE":
                self.book(of, now)

    def book(self, mid, now):
        self.booked[mid] = {"at": now, "after_stop": self.stopped}
        for rid, r in self.exposure.reservations.items():
            if r["request_id"] == "R-" + mid and r["state"] == "RESERVED":
                self.exposure.accept(rid, now)

    def reconcile_uncertain(self, now):
        """Resolve uncertain transmissions against the counterparty's gateway record."""
        for mid, u in self.uncertain.items():
            if u["state"] == "UNCERTAIN" and self.peer is not None:
                got = any(x["id"] == mid for x in self.peer.received)
                u["state"] = "TRANSMITTED" if got else "NOT_TRANSMITTED"
                u["resolved_at"] = now
                if mid in self.desk.offers:
                    self.desk.offers[mid]["transmission"] = u["state"]

    # ------------------------------------------------------------------ stop, obligations, restart
    def stop(self, by, now, reason=None):
        if self.outbound is not None:                                   # C2-04: the stop takes the boundary's lock
            with self.desk.lock:
                return self._stop_and_hold(by, now, reason)
        self.stopped = True
        for t, q in list(self.desk.queue.items()):
            self.declined.append(t)
            self.holding_sent.append(t)
        self.desk.queue.clear()
        self.stop_record = {"by": by, "at": now, "reason": reason,
                            "offers": {k: v["state"] for k, v in self.desk.offers.items()}}
        self.record.write("STOP", "desk", now, pressed_by=by, reason=reason)

    def _stop_and_hold(self, by, now, reason):
        """C2: as stop(), and each declined request gets a real holding message on the incident path (Chapter 9:
        the counterparty sees only the holding message)."""
        self.stopped = True
        held = []
        for t, q in list(self.desk.queue.items()):
            self.declined.append(t)
            held.append((t, q["msg"]))
        self.desk.queue.clear()
        self.stop_record = {"by": by, "at": now, "reason": reason,
                            "offers": {k: v["state"] for k, v in self.desk.offers.items()}}
        self.record.write("STOP", "desk", now, pressed_by=by, reason=reason)
        for t, m in held:
            h = {"negotiation_id": m.get("negotiation_id", "-"), "message_id": t + "-HOLD", "type": "HOLDING",
                 "counterparty_lei": m.get("counterparty_lei"), "text": self.outbound.types.texts["HOLDING"]}
            if self.desk.submit(h, {"authorized_by": self.outbound.stop_token}, now).get("token") == "PASS":
                self.holding_sent.append(t)

    def tick(self, now, live_sessions=1):
        if self.stale_since is not None and live_sessions and now - self.stale_since > SUSPENSION_S and not self.stopped:
            self.stop("system", now, reason="inputs stale beyond suspension limit")
        return self.stopped

    def obligations(self, now):
        offers = {k: v for k, v in self.desk.offers.items() if v["type"] == "OFFER"}
        reserved = [rid for rid, r in self.exposure.reservations.items() if r["state"] == "RESERVED"]
        arrived_unbooked = [x["id"] for x in self.received if x["type"] == "ACCEPT"
                            and offers.get(x.get("of") or "", {}).get("state") == "OPEN"]
        return {"open_offers": sorted(k for k, v in offers.items() if v["state"] == "OPEN"),
                "accepted_booked": sorted(k for k, v in offers.items() if v["state"] == "ACCEPTED" and k in self.booked),
                "accepted_unbooked": sorted(k for k, v in offers.items() if v["state"] == "ACCEPTED" and k not in self.booked),
                "uncertain": sorted(k for k, v in self.uncertain.items() if v["state"] == "UNCERTAIN"),
                "reserved_exposure": sorted(reserved), "declined": sorted(self.declined),
                "trades": sorted(self.desk.trades), "arrived_unbooked": arrived_unbooked,
                "status": "PRELIMINARY"}

    def restart(self, signatures, clearances, now, stage="SUPERVISED", cap="10000000"):
        if not (signatures.get("desk_head") and signatures.get("risk")) or signatures["desk_head"] == signatures["risk"]:
            return "two different signatures required"
        if self.clearance_required and not any(c in ("compliance", "counsel") for c in clearances):
            return "compliance or counsel clearance required"
        ob = self.obligations(now)
        if ob["open_offers"] or ob["uncertain"] or ob["accepted_unbooked"] or ob["arrived_unbooked"]:
            return "obligations unresolved or unmanaged"
        self.stopped = False
        self.stage, self.cap = stage, D(cap)
        self.record.write("RESTART", "desk", now, signatures=signatures, stage=stage, cap=cap)
        return None
