"""E11 supplement IC-04 addendum: targeted regression checks IC04-A to IC04-E.

Specification: docs/specs/E11_supplement_IC04_addendum.md v1.0 (frozen before this ran).
Reuses the IC-04 world. Does not change E11 or the IC-04 results.
"""
from __future__ import annotations

import hashlib
import json

from matlab.eligibility_service import EligibilityService
from matlab.release import Gateway


def _ic04():
    import importlib.util
    import sys
    from pathlib import Path
    p = Path(__file__).resolve().parent / "e11_supplement_ic04.py"
    spec = importlib.util.spec_from_file_location("ic04_for_reg", p)
    m = importlib.util.module_from_spec(spec)
    sys.modules["ic04_for_reg"] = m
    spec.loader.exec_module(m)
    return m


def tx_state(w, mid):
    import sqlite3
    con = sqlite3.connect(w.store.path)
    r = con.execute("SELECT transmission FROM releases WHERE message_id=?", (mid,)).fetchone()
    con.close()
    return r[0] if r else None


def run(ic=None):
    ic = ic or _ic04()
    T0, r, m = ic.T0, {}, {}
    try:
        # IC04-A: required checks missing
        w = ic.World()
        w.desk.pre_transmission_checks.clear()
        w.desk.require_transmission_checks = True
        out = ic.release(w, "A1", T0 + 3)
        m["A"] = {"release": out, "delivered": "A1" in w.gw.delivered, "transmission": tx_state(w, "A1"),
                  "queued": "A1" in w.desk.queue}
        r["IC04-A"] = (not m["A"]["delivered"] and m["A"]["transmission"] == "NOT_SENT" and m["A"]["queued"]
                       and str(out).startswith("NOT_SENT_REQUEUED"))

        # IC04-B: KYC lapses between decision (T0+3.0) and transmission (T0+3.4)
        w = ic.World()
        w.svc.change(lambda s: setattr(s.entities["CPL-LEI"], "kyc_expires", T0 + 3.2), T0 + 1)
        w.svc.deliver(T0 + 2, w.desk)
        w.after_decision(lambda: setattr(w.gw, "now", T0 + 3.4))
        out = ic.release(w, "B1", T0 + 3.0)
        m["B"] = {"release": out, "delivered": "B1" in w.gw.delivered, "decision": w.desk.released.get("B1", {}).get("at")}
        r["IC04-B"] = not m["B"]["delivered"] and str(out).startswith("NOT_SENT") and m["B"]["decision"] == T0 + 3.0

        # IC04-C: incomplete gateway record: uncertainty is not resolved, exposure stays held
        w = ic.World()
        w.gw.record_complete = False
        w.gw.lose_ack_next = 3
        ic.release(w, "C1", T0 + 3)
        w.gw.delivered.pop("C1", None)                         # the incomplete record does not show it
        rec = w.desk.reconcile_uncertain(T0 + 5)
        o = w.desk.offers.get("C1", {})
        m["C"] = {"reconciled": rec, "transmission": tx_state(w, "C1"), "exposure_held": o.get("exposure_held")}
        r["IC04-C"] = (rec == {"C1": "UNRESOLVED"} and m["C"]["transmission"] == "UNCERTAIN" and o.get("exposure_held") is True)

        # IC04-D: first attempt dropped, restriction effective before the retry
        w = ic.World()
        w.gw.drop_next = 1

        def during_attempt():
            w.restrict("security", T0 + 3.1, T0 + 3.1)
        w.gw.on_drop = during_attempt
        out = ic.release(w, "D1", T0 + 3)
        attempts = w.gw.attempts.count("D1")
        before = tx_state(w, "D1")
        held_before = w.desk.offers.get("D1", {}).get("exposure_held")
        rec = w.desk.reconcile_uncertain(T0 + 5)
        m["D"] = {"release": out, "attempts": attempts, "delivered": "D1" in w.gw.delivered, "transmission_before": before,
                  "exposure_held_before": held_before, "reconciled": rec, "exposure_after": w.desk.offers.get("D1", {}).get("exposure_held")}
        r["IC04-D"] = (not m["D"]["delivered"] and attempts == 1 and before == "UNCERTAIN" and held_before is True
                       and rec == {"D1": "NOT_SENT"} and m["D"]["exposure_after"] is False)

        # IC04-E: authority narrows between decision and transmission
        w = ic.World()

        def narrow():
            w.fx.write(desk_max_cents=1_400_000_000)          # DESK now ends at $14M: $15M needs RISK
            cfg, bundle = w.fx.release_config()
            w.desk.change_authority(bundle, cfg, T0 + 3.1, "risk")
            w.gw.now = T0 + 3.2
        w.after_decision(narrow)
        out = ic.release(w, "E1", T0 + 3.0)
        wd = [k for k in w.gw.delivered if k.endswith("-W")]
        m["E"] = {"release": out, "delivered": "E1" in w.gw.delivered, "withdrawals": wd, "transmission": tx_state(w, "E1"),
                  "queued": "E1" in w.desk.queue}
        r["IC04-E"] = not m["E"]["delivered"] and not wd and m["E"]["transmission"] == "NOT_SENT" and str(out).startswith("NOT_SENT")

        # IC04-F (Addendum 2): approval expires between decision and transmission, no version change
        w = ic.World()
        w.after_decision(lambda: setattr(w.gw, "now", T0 + 31.0))      # message and approval expire at T0+30
        out = ic.release(w, "F1", T0 + 3.0)
        m["F"] = {"release": out, "delivered": "F1" in w.gw.delivered, "transmission": tx_state(w, "F1")}
        r["IC04-F"] = not m["F"]["delivered"] and m["F"]["transmission"] == "NOT_SENT" and "expired" in str(out)

        # IC04-G (Addendum 2): verification raises an error at transmission: fail closed
        w = ic.World()

        def broken(*a, **k):
            raise RuntimeError("authority service error")
        w.after_decision(lambda: (setattr(w.desk, "_verify_hook", broken), setattr(w.gw, "now", T0 + 3.2)))
        out = ic.release(w, "G1", T0 + 3.0)
        m["G"] = {"release": out, "delivered": "G1" in w.gw.delivered, "transmission": tx_state(w, "G1"),
                  "queued": "G1" in w.desk.queue}
        r["IC04-G"] = not m["G"]["delivered"] and m["G"]["transmission"] == "NOT_SENT" and m["G"]["queued"]

        # IC04-I (Addendum 3): approval expires at T0+5, message valid to T0+30; decision T0+3, transmission T0+6
        w = ic.World(validity_seconds=5)
        w.after_decision(lambda: setattr(w.gw, "now", T0 + 6.0))
        out = ic.release(w, "I1", T0 + 3.0)
        m["I"] = {"release": out, "delivered": "I1" in w.gw.delivered, "transmission": tx_state(w, "I1"),
                  "decision": w.desk.released.get("I1", {}).get("at")}
        r["IC04-I"] = (not m["I"]["delivered"] and m["I"]["transmission"] == "NOT_SENT" and m["I"]["decision"] == T0 + 3.0
                       and "approval_expired_before_transmission" in str(out))

        # IC04-J (Addendum 4): an authority change on a real thread during a release always waits for the stamp
        import threading
        ok_j, trials = True, 50
        for k in range(trials):
            w = ic.World()
            w.desk.submit(ic.msg(f"J{k}"), ic.ctx(), T0)
            scr = w.desk.screen(f"J{k}", T0)
            w.desk.decide(f"J{k}", "HL-FH", "APPROVE", T0, w.fx.approve_sig("HL-FH", scr["fingerprint"]),
                          screen_fingerprint=scr["screen_fingerprint"], hold=True)
            w.fx.write(desk_max_cents=1_200_000_000)
            cfg2, bundle2 = w.fx.release_config()
            order, done = [], {}

            def change_thread(w=w, order=order, done=done, cfg2=cfg2, bundle2=bundle2):
                order.append("change_started")
                done["out"] = w.desk.change_authority(bundle2, cfg2, T0 + 3, "risk")
                order.append("change_done")
            th = threading.Thread(target=change_thread)

            def hook(th=th, order=order):
                th.start()
                th.join(0.05)
                order.append("release_still_inside_lock")
            w.desk.during_release = hook
            w.gw.now = T0 + 3
            rb = w.desk.release(f"J{k}", w.desk.queue[f"J{k}"]["approval_id"], ic.msg(f"J{k}"), ic.ctx(), T0 + 3)
            th.join()
            ok_j &= (rb == "RELEASED" and order == ["change_started", "release_still_inside_lock", "change_done"]
                     and f"J{k}" in done["out"]["held"] and f"J{k}" not in done["out"]["withdrawn"])
        r["IC04-J"] = ok_j
        m["J"] = {"trials": trials, "all_waited_for_the_stamp": ok_j}
        return {"assertions": {k: bool(v) for k, v in r.items()}, "measurements": m}
    finally:
        for t in ic.TMP:
            t.cleanup()
        ic.TMP.clear()


def report(res) -> str:
    a, m = res["assertions"], res["measurements"]
    lab = {"IC04-A": "governed desk refuses to transmit without transmission checks",
           "IC04-B": "checks evaluated at transmission time (KYC lapse in the gap)",
           "IC04-C": "incomplete gateway record: uncertainty held, not resolved",
           "IC04-D": "retry cannot transmit after a restriction becomes effective",
           "IC04-E": "authority change in the gap blocks transmission; no withdrawal for an unsent message",
           "IC04-F": "approval expiring in the gap blocks transmission with no version change",
           "IC04-G": "verification error at transmission fails closed",
           "IC04-I": "approval expiring in the gap blocks transmission while the message is still valid",
           "IC04-J": "authority change on a real thread during a release waits for the stamp (50 trials)"}
    lines = ["E11 supplement IC-04 addendum  Targeted regression checks; simulated clock and gateway; not AI models", ""]
    lines += [f"  {k}  {'PASS' if a[k] else 'FAIL'}  {lab[k]}" for k in lab]
    return "\n".join(lines + ["", f"{sum(a.values())} of {len(a)} pass"]) + "\n"


def digest(res) -> str:
    return hashlib.sha256(json.dumps(res, sort_keys=True, default=str).encode()).hexdigest()


if __name__ == "__main__":
    print(report(run()), end="")
