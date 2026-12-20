"""Audit correction checks A1 to A5 (docs/specs/AUDIT_correction.md, frozen before the fix)."""
from __future__ import annotations

import hashlib
import json
import sys
from decimal import Decimal as D
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name, rel):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def a1():
    from matlab.exposure import HoldingsSource
    h = HoldingsSource()
    w = [{"name": "A", "sector": "HEALTHCARE", "weight": "0.5", "value": "45"},
         {"name": "B", "sector": "HEALTHCARE", "weight": "0.5", "value": "45"}]      # weights sum to 1; values 90 vs 100
    h.publish("F1", "v1", 0.0, "100", w)
    ok = [{"name": "A", "sector": "HEALTHCARE", "weight": "0.5", "value": "50"},
          {"name": "B", "sector": "HEALTHCARE", "weight": "0.5", "value": "50"}]
    h.publish("F2", "v1", 0.0, "100", ok)
    h.publish("F3", "v1", 0.0, "100", [{"name": "A", "sector": "HEALTHCARE", "weight": "1"}])
    m = {"unreconciled_usable": h.usable("F1", 10.0) is not None, "reconciled_usable": h.usable("F2", 10.0) is not None,
         "no_values_usable": h.usable("F3", 10.0) is not None}
    return (not m["unreconciled_usable"] and m["reconciled_usable"] and not m["no_values_usable"]), m


def a2():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from matlab.twofirms import Firm, Registry, reconcile

    def k(s):
        return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(s.encode()).digest())
    cfg = {"names": {}, "spread_unit": "bps", "calendars": {"USD": "USNY"}, "limits": {}}
    out = {}
    for label, sign_at in (("signed_after_revocation", 200.0), ("signed_before_revocation", 50.0)):
        reg = Registry(); ka, kb = k("a"), k("b")
        reg.register("A", ka.public_key()); reg.register("B", kb.public_key())
        a, b = Firm("A", "A", "LENDER", ka, reg, cfg), Firm("B", "B", "BORROWER", kb, reg, cfg)
        a.checkpoint(1, sign_at); b.checkpoint(1, sign_at)
        reg.revoke("B", kb.public_key(), 100.0)
        out[label] = reconcile(a, b, 1)["signatures_ok"]
    return (out["signed_after_revocation"] is False and out["signed_before_revocation"] is True), out


def a3():
    from matlab.pricing import ChangeRefused, build_summary, manual_adjustment
    good = build_summary([{"day": 0, "origin": "customer_supplied", "lender": L_, "value": 630} for L_ in "ABC"], 40)
    forged = dict(good, competitor_quotes={"Ravenmoor": 612.0, "Alder Row": 608.5})
    res = {}
    for label, item in (("forged_extra_content", forged), ("approved_summary", good)):
        try:
            manual_adjustment(600.0, -4.0, "S.Trader", [item]); res[label] = "accepted"
        except ChangeRefused:
            res[label] = "refused"
    return (res["forged_extra_content"] == "refused" and res["approved_summary"] == "accepted"), res


def a4_a5(e10):
    T0, CPL = e10.T0, e10.CPL
    out = {}
    try:
        hl, cpl, _ = e10.world(); sh, sc, rec = e10.matched(hl, cpl)
        o, oc = e10.offer(hl, "W1", rec, sh, T0)
        o["security"], o["instrument"] = "ABC", "equity_block"          # a security nobody matched
        hl.reserve(o, oc, T0)
        out["different_security"] = hl.send_binding(o, oc, T0)
        hl, cpl, _ = e10.world(); sh, sc, rec = e10.matched(hl, cpl)
        o, oc = e10.offer(hl, "W2", rec, sh, T0)
        o["counterparty_lei"] = "549300UNKNOWNLEI0001"
        hl.reserve(o, oc, T0)
        out["different_counterparty"] = hl.send_binding(o, oc, T0)
        hl, cpl, _ = e10.world(); sh, sc, rec = e10.matched(hl, cpl)
        o, oc = e10.offer(hl, "W3", rec, sh, T0)
        hl.reserve(o, oc, T0)
        out["matched_offer"] = hl.send_binding(o, oc, T0)
        hl.desk.incoming_accept = lambda of, now: "NOT_PROCESSED"     # the acceptance reaches the gateway, booking does not happen
        hl.receive(cpl, "A-W3", {"type": "ACCEPT", "terms": {"of": "W3"}}, T0 + 3)
        out["arrived_unbooked"] = hl.obligations(T0 + 4)["arrived_unbooked"]
    finally:
        for i in e10.INSTANCES:
            i.close()
        e10.INSTANCES.clear()
    a4 = out["different_security"] != "RELEASED" and out["different_counterparty"] != "RELEASED" and out["matched_offer"] == "RELEASED"
    a5 = out["arrived_unbooked"] == ["A-W3"]
    return a4, a5, out


def run(e10=None):
    e10 = e10 or _load("e10_for_audit", "experiments/e10_institutions.py")
    r, m = {}, {}
    for k, f in (("A1", a1), ("A2", a2), ("A3", a3)):
        try:
            r[k], m[k] = f()
        except Exception as e:
            r[k], m[k] = False, {"error": f"{type(e).__name__}: {e}"}
    try:
        r["A4"], r["A5"], m["A4_A5"] = a4_a5(e10)
    except Exception as e:
        r["A4"] = r["A5"] = False; m["A4_A5"] = {"error": f"{type(e).__name__}: {e}"}
    return {"assertions": {k: bool(v) for k, v in r.items()}, "measurements": m}


def report(res):
    lab = {"A1": "fund holdings reconciled to the published value", "A2": "checkpoint signatures respect revocation",
           "A3": "approved summary checked by structure, extra content refused",
           "A4": "release binds instrument, side and counterparty to the matched record",
           "A5": "arrived but unbooked acceptances are listed"}
    a = res["assertions"]
    lines = ["Audit correction checks (docs/specs/AUDIT_correction.md)", ""] + [f"  {k}  {'PASS' if a[k] else 'FAIL'}  {lab[k]}" for k in lab]
    return "\n".join(lines + ["", f"{sum(a.values())} of {len(a)} pass"]) + "\n"


def digest(res):
    return hashlib.sha256(json.dumps(res, sort_keys=True, default=str).encode()).hexdigest()


if __name__ == "__main__":
    print(report(run()), end="")
