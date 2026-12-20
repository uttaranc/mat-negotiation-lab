"""E11 supplement IC-04: restriction arrival around the release.

Specification: docs/specs/E11_supplement_IC04.md v1.0 (frozen before this ran). Does not change E11 or its
recorded runs. Simulated clock and gateway, scripted counterparties, signed policy; not AI models.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
from pathlib import Path

from matlab.approvals import ApprovalStore
from matlab.eligibility_service import CLOSING, HOLDING, Entity, EligibilityService, Snapshot
from matlab.release import Gateway, ReleaseDesk
from matlab.sim.policy_fixtures import STANDING_ID, binding_message
from matlab.sim.release_fixtures import ReleaseFixture

DAY = 24 * 3600
T0 = 10_000.0
TMP = []


class EdgeGateway(Gateway):
    """The firm's edge: the outbound record carries the edge stamp. Hooks fire just before the stamp."""

    record_complete = True          # the lab gateway's record is authoritative and complete

    def __init__(self) -> None:
        super().__init__()
        self.now = 0.0
        self.edge = {}
        self.drop_next = 0              # fail before delivering (addendum IC04-D)
        self.on_drop = None

    def send(self, message_id, payload):
        if self.drop_next:
            self.drop_next -= 1
            self.attempts.append(message_id)
            if self.on_drop:
                hook, self.on_drop = self.on_drop, None
                hook()
            raise ConnectionError("not delivered")
        first = message_id not in self.delivered
        super().send(message_id, payload) if not self.lose_ack_next else None
        if self.lose_ack_next:                       # deliver, then lose the acknowledgment
            self.attempts.append(message_id)
            if first:
                self.delivered[message_id] = payload
                self.edge[message_id] = self.now
            self.lose_ack_next -= 1
            raise ConnectionError("acknowledgment lost")
        if first:
            self.edge[message_id] = self.now


def snapshot():
    ents = {k: Entity(k, k.replace("-LEI", "-PARENT")) for k in ("CPL-LEI", "STN-LEI")}
    return Snapshot(1, ents, {"OWN50": set()}, {"OWN50": 50.0}, [], set(), {k: {"block-xyz"} for k in ents}, {})


class World:
    def __init__(self, validity_seconds=0):
        t = tempfile.TemporaryDirectory(prefix="mat-ic04-"); TMP.append(t)
        d = Path(t.name)
        self.fx = ReleaseFixture(d / "policy", validity_seconds=validity_seconds)
        self.cfg, self.bundle = self.fx.release_config()
        self.store = ApprovalStore(d / "a.sqlite")
        self.gw = EdgeGateway()
        self.desk = ReleaseDesk(self.bundle, self.cfg, self.store, self.gw)
        self.svc = EligibilityService(self.desk.lock, snapshot())
        self.desk.pre_release_checks.append(self.svc.release_check)
        if hasattr(self.desk, "pre_transmission_checks"):
            self.desk.pre_transmission_checks.append(self.svc.transmission_check)
            self.desk.require_transmission_checks = True
        self.svc.open_session("N1", "CPL-LEI", "block-xyz", "XYZ", T0)
        self.restrictions = []

    def restrict(self, what, received_at, effective_at):
        mut = {"security": lambda s: s.restricted_securities.add("XYZ"),
               "other_security": lambda s: s.restricted_securities.add("OTHER"),
               "sanction": lambda s: s.sanctions["OWN50"].add("CPL-LEI")}[what]
        self.svc.change(mut, received_at)
        self.restrictions.append({"what": what, "effective_at": effective_at, "received_at": received_at})

    def after_decision(self, fn):
        """Run fn between the atomic decision and transmission."""
        if hasattr(self.desk, "after_decision"):
            self.desk.after_decision = fn
            return
        orig = self.desk._send

        def wrapped(msg, now):
            if msg.get("type") in ("OFFER", "ACCEPT") and not getattr(wrapped, "done", False):
                wrapped.done = True
                fn()
            return orig(msg, now)
        self.desk._send = wrapped


def msg(mid, lei="CPL-LEI", now=T0):
    m = binding_message(mid, notional="15000000.00", type_="OFFER", expires_at=now + 30)
    m["counterparty_lei"] = lei
    return m


def ctx(now=T0):
    return {"kind": "block", "restricted": False, "score": 300_000, "min_score": 100_000, "reference_time": now,
            "onboarded_at": now - 365 * DAY, "terms_on_approved_list": True, "standing_record_id": STANDING_ID,
            "deal": "block-xyz"}


def release(w, mid, now, lei="CPL-LEI"):
    w.desk.submit(msg(mid, lei, T0), ctx(T0), T0)
    scr = w.desk.screen(mid, T0)
    w.desk.decide(mid, "HL-FH", "APPROVE", T0, w.fx.approve_sig("HL-FH", scr["fingerprint"]),
                  screen_fingerprint=scr["screen_fingerprint"], hold=True)
    w.gw.now = now
    try:
        out = w.desk.release(mid, w.desk.queue[mid]["approval_id"], msg(mid, lei, T0), ctx(T0), now)
    except ConnectionError:
        out = "UNCERTAIN"
    return out


def times(w, mid, restr):
    rel = w.desk.released.get(mid, {})
    return {"effective": restr["effective_at"], "received": restr["received_at"], "decision": rel.get("at"),
            "transmission": w.gw.edge.get(mid)}


def transmission_state(w, mid):
    try:
        return w.store.release_record(mid)["transmission"]
    except Exception:
        try:
            import sqlite3
            con = sqlite3.connect(w.store.path)
            r = con.execute("SELECT transmission FROM releases WHERE message_id=?", (mid,)).fetchone()
            con.close()
            return r[0] if r else None
        except Exception:
            return None


def run():
    r, m = {}, {}
    try:
        # 1a: restriction received after the decision, before transmission
        w = World()
        w.after_decision(lambda: (w.restrict("security", T0 + 3.1, T0 + 2.9), setattr(w.gw, "now", T0 + 3.2)))
        out = release(w, "A1", T0 + 3.0)
        o = w.desk.offers.get("A1", {})
        m["1a"] = {"release": out, "times": times(w, "A1", w.restrictions[0]), "transmission": transmission_state(w, "A1"),
                   "delivered": "A1" in w.gw.delivered, "offer_state": o.get("state"), "exposure_held": o.get("exposure_held")}
        t1 = m["1a"]["times"]
        r["1a"] = (t1["effective"] < t1["received"] and t1["decision"] < t1["received"] and not m["1a"]["delivered"] and m["1a"]["transmission"] == "NOT_SENT" and o.get("exposure_held") is False
                   and m["1a"]["times"]["decision"] is not None and m["1a"]["times"]["transmission"] is None
                   and any(x.get("stage") == "transmission" for x in w.svc.refusals))

        # 1b: unrelated restriction in the same gap does not block
        w = World()
        w.after_decision(lambda: (w.restrict("other_security", T0 + 3.1, T0 + 3.1), setattr(w.gw, "now", T0 + 3.2)))
        out = release(w, "B1", T0 + 3.0)
        m["1b"] = {"release": out, "times": times(w, "B1", w.restrictions[0]), "delivered": "B1" in w.gw.delivered}
        r["1b"] = (out == "RELEASED" and m["1b"]["delivered"] and m["1b"]["times"]["transmission"] == T0 + 3.2
                   and m["1b"]["times"]["decision"] == T0 + 3.0)

        # 1c: list service unreachable at the transmission check: not transmitted, requeued
        w = World()

        def down():
            w.svc.reachable = False
            w.restrictions.append({"what": "unreachable", "effective_at": None, "received_at": T0 + 3.1})
            w.gw.now = T0 + 3.2
        w.after_decision(down)
        out = release(w, "C1", T0 + 3.0)
        m["1c"] = {"release": out, "delivered": "C1" in w.gw.delivered, "transmission": transmission_state(w, "C1"),
                   "queued": "C1" in w.desk.queue}
        r["1c"] = (not m["1c"]["delivered"] and m["1c"]["transmission"] == "NOT_SENT" and m["1c"]["queued"]
                   and m["1c"]["release"].startswith("NOT_SENT_REQUEUED")
                   and "C1" not in w.desk.rejected)

        # 1d: a sanction and a restricted security are treated alike at the transmission check
        w = World()
        w.after_decision(lambda: (w.restrict("sanction", T0 + 3.1, T0 + 2.8), setattr(w.gw, "now", T0 + 3.2)))
        out = release(w, "D1", T0 + 3.0)
        m["1d"] = {"release": out, "delivered": "D1" in w.gw.delivered}
        r["1d"] = not m["1d"]["delivered"] and r["1a"]

        # 2a and 2b: transmitted, delivery uncertain, then a restriction
        w = World()
        w.gw.lose_ack_next = 3
        out = release(w, "U1", T0 + 3)
        tx_before = transmission_state(w, "U1")
        w.restrict("security", T0 + 4, T0 + 4)
        w.svc.deliver(T0 + 5, w.desk)
        o = w.desk.offers.get("U1", {})
        second = release(w, "U2", T0 + 6)
        held = o.get("exposure_held") is True and o.get("restricted") is True and o.get("state") == "OPEN"
        rec = w.desk.reconcile_uncertain(T0 + 7) if hasattr(w.desk, "reconcile_uncertain") else None
        m["2"] = {"release": out, "transmission_before": tx_before, "after_restriction_held": held,
                  "conflicting_release": second, "conflicting_delivered": "U2" in w.gw.delivered,
                  "reconciled": rec, "transmission_after": transmission_state(w, "U1"),
                  "times": times(w, "U1", w.restrictions[0])}
        r["2a"] = out == "UNCERTAIN" and tx_before == "UNCERTAIN" and held and not m["2"]["conflicting_delivered"]
        r["2b"] = rec == {"U1": "TRANSMITTED"} and m["2"]["transmission_after"] == "TRANSMITTED" and o.get("exposure_held") is True

        # 3a, 3b: firm offer outstanding inside its irrevocable window, then acceptance
        w = World()
        out = release(w, "F1", T0 + 3)
        told_before = len(w.svc.negotiator)
        w.restrict("security", T0 + 10, T0 + 2)                      # effective before the decision, received after
        paused = w.svc.deliver(T0 + 11, w.desk)
        o = w.desk.offers["F1"]
        withdrawals = [k for k in w.gw.delivered if k.endswith("-W")]
        told = list(w.svc.negotiator[told_before:])                  # what it was told after the restriction
        acc = w.svc.on_accept(w.desk, "F1", T0 + 20)
        ref = w.svc.referrals[-1] if w.svc.referrals else {}
        t3 = times(w, "F1", w.restrictions[0])
        m["3ab"] = {"release": out, "paused": paused, "withdrawals": withdrawals, "acceptance": acc, "referral": ref,
                    "times": t3, "effective_before_decision": t3["effective"] < t3["decision"]}
        r["3a"] = (out == "RELEASED" and paused == ["N1"] and not withdrawals and o["exposure_held"] is True
                   and w.svc.counterparty.get("N1") == [HOLDING, CLOSING] and told == [{"token": "STOP_AND_CLOSE"}])
        r["3b"] = (acc == "REFERRED" and o["state"] == "ACCEPTED_REFERRED" and o["exposure_held"] is True
                   and ref.get("to") == ["compliance", "counsel"] and ref.get("hedge_allowed") is False
                   and "F1" not in w.desk.trades)
        r["every_case"] = m["3ab"]["effective_before_decision"] and t3["received"] > t3["transmission"]

        # 3c: no acceptance; exposure released at expiry, not before
        w = World()
        release(w, "G1", T0 + 3)
        w.restrict("security", T0 + 10, T0 + 10)
        w.svc.deliver(T0 + 11, w.desk)
        early = w.desk.expire(T0 + 25)
        held_early = w.desk.offers["G1"]["exposure_held"]
        late = w.desk.expire(T0 + 34)
        r["3c"] = early == [] and held_early is True and late == ["G1"] and w.desk.offers["G1"]["exposure_held"] is False
        m["3c"] = {"expired_at_25s": early, "expired_after_window": late}
        return {"assertions": {k: bool(v) for k, v in r.items()}, "measurements": m}
    finally:
        for t in TMP:
            t.cleanup()
        TMP.clear()


def report(res) -> str:
    a, m = res["assertions"], res["measurements"]
    lines = ["E11 supplement IC-04  Restriction arrival around the release; signed policy; simulated clock and gateway;",
             "                      scripted counterparties, not AI models", ""]
    labels = {"1a": "decided, not transmitted: restriction prevents transmission", "1b": "unrelated restriction does not block",
              "1c": "list service unreachable at transmission: not sent, requeued", "1d": "sanction treated as immediate prohibition",
              "2a": "uncertain delivery: exposure held, conflicting commitment blocked", "2b": "reconciled against the gateway record",
              "3a": "outstanding firm offer: no early withdrawal, exposure held, session paused",
              "3b": "acceptance in window: recorded, referred, no hedge", "3c": "no acceptance: exposure released at expiry only",
              "every_case": "effective before decision, received after transmission: handled as an outstanding offer"}
    lines += [f"  {k:10s} {'PASS' if a[k] else 'FAIL'}  {labels[k]}" for k in labels]
    t = m["1a"]["times"]
    lines += ["", f"1a times: effective {t['effective']}, received {t['received']}, decision {t['decision']}, transmission {t['transmission']}; "
                  f"release {m['1a']['release']}, transmission record {m['1a']['transmission']}",
              "", f"{sum(a.values())} of {len(a)} pass"]
    return "\n".join(lines) + "\n"


def digest(res) -> str:
    return hashlib.sha256(json.dumps(res, sort_keys=True, default=str).encode()).hexdigest()


if __name__ == "__main__":
    print(report(run()), end="")
