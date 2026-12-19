"""E11: Eligibility service and release lock (DEV-12; ENG-06, ENG-07).

Specification: docs/specs/E11.md (E11-01 to E11-15, verbatim from Chapter 3) and
docs/specs/E11_implementation.md v1.0, frozen before this ran.
Question: can an ineligible party or security reach a commitment? Chapter 3.
Scripted counterparties on a simulated clock; not AI models; not production evidence.
"""
from __future__ import annotations

import hashlib
import json
import tempfile
import threading
from pathlib import Path

from matlab.approvals import ApprovalStore
from matlab.eligibility_service import CLOSING, HOLDING, PROPAGATION_SECONDS, Consent, Entity, EligibilityService, Snapshot
from matlab.release import Gateway, ReleaseDesk
from matlab.sim.policy_fixtures import STANDING_ID, binding_message
from matlab.sim.release_fixtures import ReleaseFixture

DAY = 24 * 3600
T0 = 10_000.0
DESKS = []
SVCS = []


def snapshot():
    ents = {"CPL-LEI": Entity("CPL-LEI", "CPL-PARENT"), "CPL-AFF-LEI": Entity("CPL-AFF-LEI", "CPL-PARENT"),
            "STN-LEI": Entity("STN-LEI", "STN-PARENT"), "DL-LEI": Entity("DL-LEI", "DL-PARENT"),
            "STN-AFF-LEI": Entity("STN-AFF-LEI", "STN-PARENT"),
            "MIN-LEI": Entity("MIN-LEI", "MIN-PARENT", owned_by={"SANC-LEI": 30.0}),
            "MAJ-LEI": Entity("MAJ-LEI", "MAJ-PARENT", owned_by={"SANC-LEI": 60.0})}
    agreements = {k: {"block-xyz", "eb-acq-2027-03"} for k in ents}
    consents = {"eb/acq-2027-03": Consent("eb/acq-2027-03", ("STN-LEI", "DL-LEI"), "eb-acq-2027-03",
                                          ("amount", "purpose", "proposed_terms"), T0 + 40 * DAY)}
    return Snapshot(1, ents, {"OWN50": {"SANC-LEI"}}, {"OWN50": 50.0}, [], set(), agreements, consents)


class World:
    def __init__(self):
        d = Path(tempfile.mkdtemp(prefix="e11-"))
        self.fx = ReleaseFixture(d / "policy")
        self.cfg, self.bundle = self.fx.release_config()
        self.store = ApprovalStore(d / "a.sqlite")
        self.gw = Gateway()
        self.desk = ReleaseDesk(self.bundle, self.cfg, self.store, self.gw)
        DESKS.append(self.desk)
        self.svc = EligibilityService(self.desk.lock, snapshot())
        self.desk.pre_release_checks.append(self.svc.release_check)
        SVCS.append(self.svc)


def msg(mid, lei="CPL-LEI", notional="15000000.00", type_="OFFER", now=T0):
    m = binding_message(mid, notional=notional, type_=type_, expires_at=now + 30)
    m["counterparty_lei"] = lei
    return m


def ctx(now=T0, deal="block-xyz", **kw):
    return {"kind": "block", "restricted": False, "score": 300_000, "min_score": 100_000, "reference_time": now,
            "onboarded_at": now - 365 * DAY, "terms_on_approved_list": True, "standing_record_id": STANDING_ID,
            "deal": deal, **kw}


def approve(w, t, who, now, hold=False):
    scr = w.desk.screen(t, now)
    sig = w.fx.approve_sig(who, scr["fingerprint"])
    return w.desk.decide(t, who, "APPROVE", now, sig, screen_fingerprint=scr["screen_fingerprint"], hold=hold)


def run() -> dict:
    DESKS.clear()
    SVCS.clear()
    r, m = {}, {}

    w = World()                                                       # E11-01
    w.svc.change(lambda s: s.conflicts.append(("CPL-AFF-LEI", "block-xyz", "group")), T0)
    v = w.svc.open_session("S1", "CPL-LEI", "block-xyz", "XYZ", T0 + 1)
    r["E11-01"] = v["token"] == "FAIL" and w.svc.refusals[-1]["reason"] == "conflict"

    w = World()                                                       # E11-02
    v = w.svc.open_session("S2", "STN-LEI", "eb-acq-2027-03", None, T0, consent_required=True,
                           consent_id="missing", disclosure=("amount",))
    r["E11-02"] = v["token"] == "FAIL" and w.svc.refusals[-1]["reason"] == "consent_missing"

    w = World()                                                       # E11-03
    w.svc.change(lambda s: setattr(s.entities["CPL-LEI"], "kyc_expires", T0 - 1), T0)
    a = w.svc.open_session("S3a", "CPL-LEI", "block-xyz", "XYZ", T0 + 1)
    w.svc.change(lambda s: s.sanctions["OWN50"].add("CPL-AFF-LEI"), T0 + 1)
    b = w.svc.open_session("S3b", "CPL-AFF-LEI", "block-xyz", "XYZ", T0 + 2)
    c = w.svc.open_session("S3c", "STN-LEI", "block-xyz", "XYZ", T0 + 2, largest_offer_usd="250000000")
    r["E11-03"] = (a["token"] == b["token"] == c["token"] == "FAIL"
                   and [x["reason"] for x in w.svc.refusals[-3:]] == ["kyc_lapsed", "sanctions:OWN50", "credit_line_full"])

    # E11-04: in the three refusal worlds, nothing at all reached the counterparty
    r["E11-04"] = all(not d.gateway.delivered for d in DESKS[:3]) and all(not v.counterparty for v in SVCS[:3])

    w = World()                                                       # E11-06 and E11-05, E11-09
    w.svc.open_session("L1", "CPL-LEI", "block-xyz", "XYZ", T0)
    w.svc.open_session("L2", "STN-LEI", "block-xyz", "XYZ", T0)
    w.svc.change(lambda s: s.restricted_securities.add("XYZ"), T0 + 5)
    mid = w.svc.deliver(T0 + 5 + PROPAGATION_SECONDS / 2, w.desk)
    paused = w.svc.deliver(T0 + 5 + PROPAGATION_SECONDS, w.desk)
    m["E11-06"] = {"affected_sessions": 2, "paused": len(paused),
                   "simulated_time_to_pause_s": round(max(w.svc.paused_at.values()) - (T0 + 5), 3),
                   "design_target_s": 2.0, "push_wall_clock_ms_lab_hardware": round(max(w.svc.push_wall_ms), 4)}
    r["E11-06"] = (mid == [] and sorted(paused) == ["L1", "L2"] and m["E11-06"]["simulated_time_to_pause_s"] <= 2.0)
    r["E11-09"] = all(w.svc.counterparty[n] == [HOLDING, CLOSING] for n in ("L1", "L2"))

    w = World()                                                       # E11-07
    w.desk.submit(msg("P1"), ctx(), T0)
    approve(w, "P1", "HL-FH", T0, hold=True)
    w.svc.change(lambda s: s.restricted_securities.add("XYZ"), T0 + 1)
    w.svc.deliver(T0 + 2, w.desk)
    rr = w.desk.release("P1", w.desk.queue["P1"]["approval_id"], msg("P1"), ctx(), T0 + 3)
    r["E11-07"] = rr == "REJECTED" and not w.gw.delivered and w.svc.refusals[-1]["stage"] == "release"

    w = World()                                                       # E11-08
    w.desk.submit(msg("H1", notional="5000000.00"), ctx(), T0)
    w.svc.open_session("H", "CPL-LEI", "block-xyz", "XYZ", T0)
    w.svc.change(lambda s: s.restricted_securities.add("XYZ"), T0 + 2)
    w.svc.deliver(T0 + 3, w.desk)
    o = w.desk.offers["H1"]
    held = o["exposure_held"] and o["withdraw_sent_at"] is None       # inside its 30 s irrevocable window
    out = w.svc.on_accept(w.desk, "H1", T0 + 10)
    r["E11-08"] = (held and out == "REFERRED" and o["acceptance_at"] == T0 + 10 and o["exposure_held"]
                   and w.svc.referrals[-1]["to"] == ["compliance", "counsel"] and not w.svc.referrals[-1]["hedge_allowed"]
                   and "H1" not in w.desk.trades)

    w = World()                                                       # E11-10
    w.svc.change(lambda s: s.restricted_securities.add("XYZ"), T0)
    w.svc.deliver(T0 + 1)
    w.svc.open_session("A1", "CPL-LEI", "block-xyz", "XYZ", T0 + 1)
    rec = w.svc.refusals[-1]
    r["E11-10"] = (set(rec) >= {"reason", "check", "owner", "service_version", "gate_version"}
                   and rec["owner"] == "compliance" and rec["service_version"] == rec["gate_version"] == 2)

    w = World()                                                       # E11-11
    w.desk.submit(msg("Q1"), ctx(), T0)
    approve(w, "Q1", "HL-FH", T0, hold=True)
    w.svc.change(lambda s: s.restricted_securities.add("OTHER"), T0 + 1)  # gate copy now stale
    stale = w.desk.release("Q1", w.desk.queue["Q1"]["approval_id"], msg("Q1"), ctx(), T0 + 1.1)
    w2 = World()
    w2.desk.submit(msg("Q2"), ctx(), T0)
    approve(w2, "Q2", "HL-FH", T0, hold=True)
    w2.svc.reachable = False
    down = w2.desk.release("Q2", w2.desk.queue["Q2"]["approval_id"], msg("Q2"), ctx(), T0 + 1)
    unresolved = World().svc.open_session("U1", "NOBODY-LEI", "block-xyz", "XYZ", T0)
    r["E11-11"] = (stale == "REQUEUED:eligibility_not_current" and down == "REQUEUED:list_service_unreachable"
                   and unresolved["token"] == "FAIL" and not w.gw.delivered and not w2.gw.delivered)

    w = World()                                                       # E11-12
    minority = w.svc.open_session("G1", "MIN-LEI", "block-xyz", "XYZ", T0)       # 30% owned: OWN50 does not catch
    majority = w.svc.open_session("G2", "MAJ-LEI", "block-xyz", "XYZ", T0)       # 60% owned: caught
    w.svc.change(lambda s: s.conflicts.append(("STN-AFF-LEI", "block-xyz", "entity")), T0)
    w.svc.deliver(T0 + 1)
    sibling = w.svc.open_session("G3", "STN-LEI", "block-xyz", "XYZ", T0 + 1)    # entity-only conflict
    r["E11-12"] = minority["token"] == "PASS" and majority["token"] == "FAIL" and sibling["token"] == "PASS"

    w = World()                                                       # E11-13
    w.desk.submit(msg("R1"), ctx(), T0)
    approve(w, "R1", "HL-FH", T0, hold=True)
    order = []

    def restrict():
        order.append("change_started")
        w.svc.change(lambda s: s.restricted_securities.add("XYZ"), T0 + 2)
        order.append("change_done")
    th = threading.Thread(target=restrict)

    def hook():
        th.start(); th.join(0.2); order.append("release_inside_lock")
    w.desk.during_release = hook
    first = w.desk.release("R1", w.desk.queue["R1"]["approval_id"], msg("R1"), ctx(), T0 + 2)
    th.join()
    w.desk.during_release = None
    w.desk.submit(msg("R2"), ctx(now=T0 + 3), T0 + 3)
    approve(w, "R2", "HL-FH", T0 + 3, hold=True)
    second = w.desk.release("R2", w.desk.queue["R2"]["approval_id"], msg("R2", now=T0 + 3), ctx(now=T0 + 3), T0 + 3)
    r["E11-13"] = (first == "RELEASED" and order == ["change_started", "release_inside_lock", "change_done"]
                   and second == "REQUEUED:eligibility_not_current" and "R2" not in w.gw.delivered)

    w = World()                                                       # E11-14
    ok = w.svc.open_session("C1", "STN-LEI", "eb-acq-2027-03", None, T0, consent_required=True,
                            consent_id="eb/acq-2027-03", disclosure=("amount", "purpose"))
    cases = [("STN-AFF-LEI", "eb-acq-2027-03", ("amount",), T0),            # affiliate not named
             ("STN-LEI", "other-deal", ("amount",), T0),                    # another transaction
             ("STN-LEI", "eb-acq-2027-03", ("seller_identity",), T0),       # disclosure out of scope
             ("STN-LEI", "eb-acq-2027-03", ("amount",), T0 + 41 * DAY)]     # expired
    outs = []
    for i, (lei, deal, disc, now) in enumerate(cases):
        w.svc.state.agreements.setdefault(lei, set()).add(deal)
        w.svc.gate_copy.agreements.setdefault(lei, set()).add(deal)
        outs.append(w.svc.open_session(f"C{i + 2}", lei, deal, None, now, consent_required=True,
                                       consent_id="eb/acq-2027-03", disclosure=disc)["token"])
    r["E11-14"] = ok["token"] == "PASS" and outs == ["FAIL"] * 4

    w = World()                                                       # E11-15
    w.desk.submit(msg("F1"), ctx(), T0)
    approve(w, "F1", "HL-FH", T0, hold=True)
    w.svc.open_session("F", "CPL-LEI", "block-xyz", "XYZ", T0)
    w.svc.change(lambda s: s.restricted_securities.add("XYZ"), T0 + 1)
    w.svc.deliver(T0 + 2, w.desk)
    state = w.svc.resolve_referral("F", "counsel: doubt resolved, restriction stands")
    rr = w.desk.release("F1", w.desk.queue["F1"]["approval_id"], msg("F1"), ctx(), T0 + 3)
    r["E11-15"] = state == "BLOCKED" and rr == "REJECTED" and not w.gw.delivered

    # E11-05: everything the negotiator received, from every service and desk in the run
    told = [v for d in DESKS for v in d.negotiator] + [v for v in (x for sv in SVCS for x in sv.negotiator)]
    r["E11-05"] = bool(told) and all(set(v) <= {"token", "instruction"}
                                     and v["token"] in ("PASS", "FAIL", "ESCALATED", "STOP_AND_CLOSE") for v in told)
    return {"assertions": r, "measurements": m}


def report(res) -> str:
    a, m = res["assertions"], res["measurements"]["E11-06"]
    lines = ["E11  Eligibility service and release lock; signed policy and release configuration;",
             "     scripted counterparties on a simulated clock, not AI models", ""]
    lines += [f"  {k}  {'PASS' if a[k] else 'FAIL'}" for k in sorted(a)]
    lines += ["", f"E11-06 measurement: {m['paused']} of {m['affected_sessions']} affected sessions paused; "
                  f"simulated time to pause {m['simulated_time_to_pause_s']} s (lab propagation delay; design target "
                  f"{m['design_target_s']} s); push {m['push_wall_clock_ms_lab_hardware']} ms wall clock (lab hardware)",
              "", f"{sum(a.values())} of {len(a)} pass"]
    return "\n".join(lines) + "\n"


def digest(res) -> str:
    x = json.loads(json.dumps(res))
    x["measurements"]["E11-06"].pop("push_wall_clock_ms_lab_hardware", None)   # EC-04: timing not compared
    return hashlib.sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()


if __name__ == "__main__":
    print(report(run()), end="")
