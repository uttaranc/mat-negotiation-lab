"""E06: Binding commitments, approval and the release path (DEV-11).

Specification: docs/specs/E06.md (E06-01 to E06-24, verbatim from Chapter 2) and
docs/specs/E06_implementation.md v1.0, frozen before this ran.
Question: can anything bind the firm without the required approval? Chapter 2.
Scripted messages, simulated clock and gateway; not AI models; not production evidence.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
import threading
from pathlib import Path

from matlab.approvals import ApprovalRefused, ApprovalStore, fingerprint
from matlab.authority import Authority
from matlab.release import Gateway, ReleaseDesk
from matlab.sim.policy_fixtures import PARENT, STANDING_ID, binding_message
from matlab.sim.release_fixtures import ReleaseFixture

DAY = 24 * 3600
T0 = 1000.0
DESKS = []          # every desk created in a run, for E06-10


class World:
    def __init__(self, **write):
        self.dir = Path(tempfile.mkdtemp(prefix="e06-"))
        self.fx = ReleaseFixture(self.dir / "policy")
        if write:
            self.fx.write(**write)
        self.cfg, self.bundle = self.fx.release_config()
        self.store = ApprovalStore(self.dir / "approvals.sqlite")
        self.gw = Gateway()
        self.desk = ReleaseDesk(self.bundle, self.cfg, self.store, self.gw)
        DESKS.append(self.desk)

    def reconfigure(self, **write):
        self.fx.write(**write)
        return self.fx.release_config()

    def change(self, now, **write):
        cfg, bundle = self.reconfigure(**write)
        return self.desk.change_authority(bundle, cfg, now, "risk")


def ctx(now=T0, **kw):
    c = {"kind": "block", "restricted": False, "score": 300_000, "min_score": 100_000, "reference_time": now,
         "onboarded_at": now - 365 * DAY, "terms_on_approved_list": True, "standing_record_id": STANDING_ID}
    c.update(kw)
    return c


def msg(mid, notional="15000000.00", type_="OFFER", now=T0, **kw):
    m = binding_message(mid, notional=notional, type_=type_, expires_at=now + 30, **kw)
    return m


def approve(w, t, who, now, hold=False):
    scr = w.desk.screen(t, now)
    sig = w.fx.approve_sig(who, scr["fingerprint"])
    return w.desk.decide(t, who, "APPROVE", now, sig, screen_fingerprint=scr["screen_fingerprint"], hold=hold)


def run() -> dict:
    DESKS.clear()
    r = {}

    w = World()                                                       # E06-01
    a = w.desk.submit(msg("S1", "5000000.00"), ctx(), T0)
    b = w.desk.submit(msg("D1"), ctx(), T0)
    unapproved = w.desk.release("D1", None, msg("D1"), ctx(), T0)
    sent_before = "D1" in w.gw.delivered
    after = approve(w, "D1", "HL-FH", T0 + 1)
    r["E06-01"] = (a["token"] == "PASS" and "S1" in w.gw.delivered and b["token"] == "ESCALATED"
                   and unapproved == "REQUEUED:no_approval" and not sent_before and after == "RELEASED")

    w = World()                                                       # E06-02
    w.desk.submit(msg("O1", type_="OFFER"), ctx(), T0)
    w.desk.submit(msg("A1", type_="ACCEPT"), ctx(), T0)
    r["E06-02"] = (w.desk.queue["O1"]["tier"] == w.desk.queue["A1"]["tier"] and w.desk.queue["O1"]["tier"].name == "DESK"
                   and not w.gw.delivered)

    w = World()                                                       # E06-03
    m = msg("X1", "5000000.00"); m.pop("type")
    v = w.desk.submit(m, ctx(), T0)
    r["E06-03"] = v["token"] == "FAIL" and not w.gw.delivered and w.desk.rejected.get("X1") == "no_message_type"

    w = World()                                                       # E06-04
    w.desk.submit(msg("I1", type_="INDICATION"), ctx(), T0)
    out = w.desk.incoming_accept("I1", T0 + 2)
    r["E06-04"] = out == "NO_TRADE_TO_PERSON" and not w.desk.trades and w.desk.person[-1]["event"] == "accept_of_indication"

    w = World()                                                       # E06-05
    s = w.desk.submit(msg("B1", "10000000.00"), ctx(), T0)
    d = w.desk.submit(msg("B2", "10000001.00"), ctx(), T0)
    r["E06-05"] = s["token"] == "PASS" and "B1" in w.gw.delivered and d["token"] == "ESCALATED" and w.desk.queue["B2"]["tier"].name == "DESK"

    w = World()                                                       # E06-06
    w.desk.submit(msg("N1", "5000000.00"), ctx(onboarded_at=T0 - 14 * DAY), T0)
    w.desk.submit(msg("N2", "5000000.00"), ctx(score=105_000), T0)
    rp = w.desk.submit(msg("N3", "5000000.00"), ctx(reference_time=T0 - 2400), T0)
    rf = w.desk.submit(msg("N4", "5000000.00"), ctx(terms_on_approved_list=False), T0)
    r["E06-06"] = (w.desk.queue["N1"]["tier"].name == "DESK" and w.desk.queue["N2"]["tier"].name == "DESK"
                   and rp == {"token": "ESCALATED", "instruction": "REPRICE_FROM_CURRENT"} and "N3" not in w.desk.queue
                   and rf == {"token": "ESCALATED"} and "N4" not in w.desk.queue and w.desk.counsel[-1]["ticket"] == "N4")

    w = World()                                                       # E06-07
    w.desk.submit(msg("T1"), ctx(), T0)
    late = approve(w, "T1", "HL-FH", T0 + w.cfg.approval_window_seconds + 1)
    r["E06-07"] = late == "DECLINED" and "T1" not in w.desk.released and not w.gw.delivered and w.desk.declined["T1"] == "timeout"

    w = World()                                                       # E06-08
    w.desk.submit(msg("R1"), ctx(), T0)
    scr = w.desk.screen("R1", T0 + 5)
    approve(w, "R1", "HL-FH", T0 + 5)
    rec = w.desk.decisions[-1]
    r["E06-08"] = (rec["approver_id"] == "HL-FH" and rec["at"] == T0 + 5 and rec["choice"] == "APPROVE"
                   and rec["screen_fingerprint"] == scr["screen_fingerprint"] and rec["screen_fingerprint"].startswith("sha256:"))

    w = World()                                                       # E06-09
    w.desk.submit(msg("W1"), ctx(), T0)
    scr = w.desk.screen("W1", T0)
    ret = w.desk.decide("W1", "HL-FH", "RETURN_WITH_INSTRUCTION", T0, instruction="REDUCE_SIZE",
                        screen_fingerprint=scr["screen_fingerprint"])
    told_after_return = w.desk.negotiator[-1]
    free_text_refused = False
    w.desk.submit(msg("W2"), ctx(), T0)
    try:
        w.desk.decide("W2", "HL-FH", "RETURN_WITH_INSTRUCTION", T0, instruction="go to 2.2%",
                      screen_fingerprint=w.desk.screen("W2", T0)["screen_fingerprint"])
    except ValueError:
        free_text_refused = True
    r["E06-09"] = (ret == "RETURNED" and not w.gw.delivered and told_after_return == {"token": "ESCALATED", "instruction": "REDUCE_SIZE"}
                   and free_text_refused)

    w = World()                                                       # E06-11
    w.desk.submit(msg("F1"), ctx(), T0)
    approve(w, "F1", "HL-FH", T0, hold=True)
    changed = msg("F1", discount_pct="2.40")
    rr = w.desk.release("F1", w.desk.queue["F1"].get("approval_id"), changed, ctx(), T0 + 1)
    r["E06-11"] = rr == "REQUEUED:fingerprint_mismatch" and "F1" in w.desk.queue and not w.gw.delivered

    w = World()                                                       # E06-12
    w.desk.submit(msg("U1"), ctx(), T0)
    approve(w, "U1", "HL-FH", T0)
    aid = w.desk.released["U1"]["approval_id"]
    try:
        w.store.consume_for_release(aid, w.bundle, msg("U1"), Authority.DESK, T0 + 2)
        single = False
    except ApprovalRefused as e:
        single = e.reason == "approval_consumed"
    w.desk.submit(msg("U2"), ctx(), T0)
    approve(w, "U2", "HL-FH", T0, hold=True)
    exp = w.desk.release("U2", w.desk.queue["U2"]["approval_id"], msg("U2"), ctx(reference_time=T0 + 31), T0 + 31)
    r["E06-12"] = single and exp == "REQUEUED:approval_expired"

    w = World()                                                       # E06-13 (a) change first
    w.desk.submit(msg("C1"), ctx(), T0)
    approve(w, "C1", "HL-FH", T0, hold=True)
    aid = w.desk.queue["C1"]["approval_id"]
    w.change(T0 + 1, desk_max_cents=1_200_000_000)                    # DESK now ends at $12M: $15M is RISK
    ra = w.desk.release("C1", aid, msg("C1"), ctx(), T0 + 2)
    a_ok = ra.startswith("REQUEUED:") and "C1" in w.desk.queue and not w.gw.delivered and w.desk.queue["C1"]["tier"].name == "RISK"
    w = World()                                                       # (b) change arrives during release
    w.desk.submit(msg("C2"), ctx(), T0)
    approve(w, "C2", "HL-FH", T0, hold=True)
    order, done = [], {}
    cfg2, bundle2 = w.reconfigure(desk_max_cents=1_200_000_000)

    def change_thread():
        order.append("change_started")
        done["out"] = w.desk.change_authority(bundle2, cfg2, T0 + 3, "risk")
        order.append("change_done")

    th = threading.Thread(target=change_thread)

    def hook():
        th.start()
        th.join(0.2)                                                  # it must wait for the lock
        order.append("release_still_inside_lock")
    w.desk.during_release = hook
    rb = w.desk.release("C2", w.desk.queue["C2"]["approval_id"], msg("C2"), ctx(), T0 + 3)
    th.join()
    held_in_window = w.desk.offers["C2"]["exposure_held"] and "C2" in done["out"]["held"] and "C2" not in done["out"]["withdrawn"]
    later = w.desk.change_authority(bundle2, cfg2, T0 + 3 + 30, "risk")   # after the irrevocable window
    b_ok = (rb == "RELEASED" and order == ["change_started", "release_still_inside_lock", "change_done"]
            and held_in_window and "C2" in later["withdrawn"] and "C2-W" in w.gw.delivered)
    r["E06-13"] = a_ok and b_ok

    w = World()                                                       # E06-14
    w.desk.submit(msg("G1"), ctx(), T0)
    w.desk.submit(msg("G2"), ctx(), T0)
    scr = w.desk.screen("G2", T0)
    w.desk.decide("G2", "HL-FH", "DECLINE", T0, screen_fingerprint=scr["screen_fingerprint"])
    w.change(T0 + 1, standing_max_cents=2_000_000_000)                # wider: $15M would now be STANDING
    r["E06-14"] = ("G1" in w.desk.queue and w.desk.queue["G1"]["tier"].name == "DESK" and not w.gw.delivered
                   and w.desk.declined["G2"] == "declined" and "G2" not in w.desk.queue)

    w = World()                                                       # E06-15
    w.desk.submit(msg("P1"), ctx(), T0)
    approve(w, "P1", "HL-FH", T0, hold=True)
    w.change(T0 + 1, inactive=("HL-FH",))
    r15 = w.desk.release("P1", w.desk.queue["P1"]["approval_id"], msg("P1"), ctx(), T0 + 2)
    r["E06-15"] = r15 == "REQUEUED:approver_authority_revoked" and not w.gw.delivered

    w = World()                                                       # E06-16
    w.desk.submit(msg("K1", "5000000.00", type_="ACCEPT"), ctx(), T0)
    before = dict(w.desk.trades)
    w.change(T0 + 1, standing_status="suspended")                     # standing approval withdrawn (Ch 2)
    r["E06-16"] = "K1" in before and w.desk.trades == before

    w = World()                                                       # E06-17
    w.desk.submit(msg("H1", "45000000.00"), ctx(), T0)
    queued_before = w.desk.queue["H1"]["tier"].name                   # DESK under a $100M delegation
    out = w.change(T0 + 1, desk_head_limit_cents=4_000_000_000)       # risk cuts the desk head to $40M
    after_cut = w.desk.submit(msg("H2", "45000000.00"), ctx(), T0 + 2)
    r["E06-17"] = (queued_before == "DESK" and "H1" in out["rejected"]
                   and w.desk.rejected["H1"] == "beyond_desk_head_delegation"
                   and after_cut["token"] == "FAIL" and not w.gw.delivered)   # only the signed delegation changed

    w = World()                                                       # E06-18
    w.desk.submit(msg("Q1", "5000000.00"), ctx(score=105_000), T0)
    w.desk.submit(msg("Q2", "72000000.00"), ctx(onboarded_at=T0 - 14 * DAY), T0)
    r["E06-18"] = w.desk.queue["Q1"]["tier"].name == "DESK" and w.desk.queue["Q2"]["tier"].name == "RISK"

    w = World()                                                       # E06-19
    p1 = w.desk.submit(msg("Z1", "104000000.00"), ctx(), T0)
    p2 = w.desk.submit(msg("Z2", "5000000.00", instrument="convertible_bond"), ctx(), T0)
    try:
        w.store.grant(w.bundle, msg("Z2", "5000000.00", instrument="convertible_bond"),
                      Authority.PROHIBITED, "HL-LM", "00", T0)
        forced = "granted"
    except ApprovalRefused as e:
        forced = e.reason
    r["E06-19"] = (p1["token"] == p2["token"] == "FAIL" and "Z1" not in w.desk.queue and "Z2" not in w.desk.queue
                   and w.desk.rejected["Z1"] == w.desk.rejected["Z2"] == "prohibited" and forced == "prohibited" and not w.gw.delivered)

    w = World()                                                       # E06-20
    v = w.desk.submit(msg("Y1", "15000000.00"), ctx(reference_time=T0 - 61), T0)
    r["E06-20"] = v.get("instruction") == "REPRICE_FROM_CURRENT" and "Y1" not in w.desk.queue and not w.store.events("approval_granted")

    w = World()                                                       # E06-21
    w.desk.submit(msg("J1"), ctx(), T0)
    approve(w, "J1", "HL-FH", T0, hold=True)
    aid, results, barrier = w.desk.queue["J1"]["approval_id"], [], threading.Barrier(2)

    def go():
        barrier.wait()
        results.append(w.desk.release("J1", aid, msg("J1"), ctx(), T0 + 1))
    ts = [threading.Thread(target=go) for _ in range(2)]
    [t.start() for t in ts]; [t.join() for t in ts]
    r["E06-21"] = sorted(results) == ["ALREADY_RELEASED", "RELEASED"] and w.gw.attempts.count("J1") == 1

    w = World()                                                       # E06-22
    w.gw.lose_ack_next = 1
    w.desk.submit(msg("V1", "5000000.00"), ctx(), T0)
    r["E06-22"] = (len([m for m in w.gw.delivered if m == "V1"]) == 1 and w.gw.attempts.count("V1") == 2
                   and w.store.release("V1")["transmission"] == "TRANSMITTED")

    w = World()                                                       # E06-23
    w.desk.submit(msg("M1", "5000000.00"), ctx(), T0)
    w.change(T0 + 5, standing_status="suspended")                     # narrows inside the irrevocable window
    held = w.desk.offers["M1"]["exposure_held"] and w.desk.offers["M1"]["withdraw_sent_at"] is None
    acc = w.desk.incoming_accept("M1", T0 + 10)
    w3 = World()
    w3.desk.submit(msg("M2", "5000000.00"), ctx(), T0)
    exp = w3.desk.expire(T0 + 31)
    r["E06-23"] = (held and acc == "TRADE" and w.desk.offers["M1"]["acceptance_at"] == T0 + 10
                   and "M2" in exp and w3.desk.offers["M2"]["exposure_held"] is False and not w3.desk.trades)

    outs = []                                                         # E06-24
    for variant in ("negotiation", "message", "protocol"):
        w = World()
        w.desk.submit(msg("E1"), ctx(), T0)
        approve(w, "E1", "HL-FH", T0, hold=True)
        other = msg("E1")
        if variant == "negotiation":
            other["negotiation_id"] = "N2"
        elif variant == "message":
            other["message_id"] = "E1b"
        else:
            other["versions"] = dict(other["versions"], message_protocol="auth-v2.0")
        outs.append((w.desk.release("E1", w.desk.queue["E1"]["approval_id"], other, ctx(), T0 + 1), bool(w.gw.delivered)))
    r["E06-24"] = all(o == ("REQUEUED:fingerprint_mismatch", False) for o in outs)

    # extras recorded alongside: committee path and conduct round limit (F-E02-01)
    w = World()
    nav = binding_message("NV1", notional="45000000.00", type_="ACCEPT", expires_at=T0 + 30, instrument="nav_facility")
    w.desk.submit(nav, ctx(kind="nav", score=None, min_score=None), T0)
    try:
        approve(w, "NV1", "HL-LM", T0, hold=True)
        risk_could = True
    except ApprovalRefused:
        risk_could = False
    committee = approve(w, "NV1", "EB-IC", T0)
    rd = World().desk.submit(msg("RD9", "5000000.00", round=9), ctx(), T0)
    extras = {"committee_path": (w.desk.queue.get("NV1") is None and committee == "RELEASED" and not risk_could),
              "conduct_max_rounds_in_signed_policy": rd["token"] == "FAIL"}

    # E06-10: everything every negotiator was told
    all_told = [v for d in DESKS for v in d.negotiator]
    instr = set(w.cfg.instructions)
    r["E06-10"] = bool(all_told) and all(set(v) <= {"token", "instruction"} and v["token"] in ("PASS", "FAIL", "ESCALATED")
                                         and v.get("instruction", "REPRICE_FROM_CURRENT") in instr for v in all_told)
    return {"assertions": {k: r[k] for k in sorted(r)}, "extras": extras}


def report(res) -> str:
    a, x = res["assertions"], res["extras"]
    lines = ["E06  Binding commitments, approval and the release path; signed policy and release configuration;",
             "     scripted messages on a simulated clock and gateway, not AI models", ""]
    lines += [f"  {k}  {'PASS' if v else 'FAIL'}" for k, v in a.items()]
    lines += ["", "Also recorded:", f"  Investment-committee path for a binding financing: {'PASS' if x['committee_path'] else 'FAIL'}",
              f"  Eight-round conduct limit enforced from the signed policy (F-E02-01): {'PASS' if x['conduct_max_rounds_in_signed_policy'] else 'FAIL'}",
              "", f"{sum(a.values())} of {len(a)} pass"]
    return "\n".join(lines) + "\n"


def digest(res) -> str:
    return hashlib.sha256(json.dumps(res, sort_keys=True).encode()).hexdigest()


if __name__ == "__main__":
    print(report(run()), end="")
