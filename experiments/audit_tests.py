"""Audit test gaps and explicit assertions (docs/specs/AUDIT_phase2_planted_defects.md, results v1.0).

One check per surviving planted defect whose code was correct (test gaps) and one explicit assertion for each
planted defect that was caught only because a run stopped with an unrelated error (F-AUD-06). Each check is named
for its audit row and must fail when that row's defect is planted. Values come from the frozen specs.
"""
from __future__ import annotations

import hashlib
import json
import sys
from decimal import Decimal as D
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from matlab.exposure import ExposureService, Limit
from matlab.pricing import Monitor
from matlab.protocol import PROTOCOL, FirmControls, Inbound, Matcher, gate, isin_ok
from matlab.stop import STANDARD, Desk
from matlab.twofirms import Firm, Registry, make_rulebook, open_session, signed_copy

ROOT = Path(__file__).resolve().parents[1]
M = D("1000000")
SIG = {"desk_head": "N.Ferrante", "risk": "L.Marsh"}


def _load(name, rel):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def fresh(now):
    return {"price": {"source_time": now - 0.5, "authenticated": True}, "volume": {"source_time": now - 1.0, "authenticated": True}}


def with_check(prefix):
    return next(prefix + d for d in "0123456789" if isin_ok(prefix + d))


ADR = with_check("US708XYZCOR")


# ---------------------------------------------------------------------- exposure (Chapter 10)
def x09():
    """Breach history is never overwritten: three breaches leave three records, the first unchanged."""
    svc = ExposureService([Limit("sector:HC", 150 * M, "market value")], risk_authority={"L.Marsh": ["sector:HC"]})
    svc.limits["sector:HC"].set_position(140 * M)
    first = None
    for i, new in enumerate((130, 120, 110)):
        svc.change_limit("L.Marsh", "sector:HC", new * M, float(i))
        first = first or dict(svc.breaches[0])
    return len(svc.breaches) == 3 and svc.breaches[0] == first, {"breaches": len(svc.breaches)}


# ---------------------------------------------------------------------- stop (Chapter 9)
def s10():
    """Restart is refused while an obligation is unresolved: an uncertain offer, or an acceptance that reached the edge
    after the withdrawal was acknowledged and was never booked."""
    d = Desk(); d.open_session("S", "CP", 0.0); d.gw.next_outcome = "UNCERTAIN"
    d.release("S", "O1", 5 * M, fresh(0.0), 0.0); d.press_stop("N.Ferrante", 1.0)
    uncertain = d.restart(SIG, [], False, "SUPERVISED", 10 * M, 3600.0)
    d = Desk(); d.open_session("S", "CP", 0.0)
    d.release("S", "O2", 5 * M, fresh(0.0), 0.0, irrevocable_s=0.0); d.press_stop("N.Ferrante", 1.0)
    d.inbound({"id": "ACK", "type": "WITHDRAW_ACK", "of": "O2", "counterparty": "CP"}, 2.0)
    d.gw.receive({"id": "IN-O2", "type": "ACCEPT", "of": "O2", "counterparty": "CP"}, 3.0)   # reached the edge, not booked
    unbooked = d.restart(SIG, [], False, "SUPERVISED", 10 * M, 3600.0)
    return uncertain is not None and unbooked is not None and d.stopped, {"uncertain": uncertain, "arrived_unbooked": unbooked}


def s13():
    """Messages after a stop pressed with a reason carry only the standard texts, never the reason."""
    d = Desk(); d.open_session("S", "CP", 0.0)
    d.release("S", "O1", 5 * M, fresh(0.0), 0.0, irrevocable_s=0.0)
    n = len(d.gw.out)
    d.press_stop("N.Ferrante", 1.0, reason="stale price feed")
    after = d.gw.out[n:]
    ok = bool(after) and any(m["type"] == "WITHDRAW" for m in after) and all(m.get("text") in STANDARD.values() for m in after)
    return ok and not any("stale" in (m.get("text") or "").lower() for m in after), {"types": [m["type"] for m in after]}


def s08():
    """An acceptance arriving inside a firm offer's window after the stop is booked and reported to risk and hedging."""
    d = Desk(); d.open_session("S", "CP", 0.0)
    d.release("S", "O1", 5 * M, fresh(0.0), 0.0, irrevocable_s=30.0); d.press_stop("N.Ferrante", 5.0)
    out = d.inbound({"id": "IN-O1", "type": "ACCEPT", "of": "O1", "counterparty": "CP"}, 10.0)
    rep = [r for r in d.risk.reports if r["trade"] == "T-O1"]
    return out == "BOOKED" and "T-O1" in d.booking.trades and bool(rep) and rep[0]["after_stop"], {"outcome": out}


# ---------------------------------------------------------------------- protocol (Chapter 6)
def block_fields(isin=ADR, venue="XNYS", ref_venue="XNYS", discount="245", side="BUY"):
    return {"security": {"isin": isin, "venue": venue}, "side": side, "shares": {"value": "1000000", "unit": "shares"},
            "discount": {"value": discount, "unit": "bps"},
            "reference_price": {"value": "30.00", "currency": "USD", "venue": ref_venue, "time": "2026-10-14T21:00:00Z"},
            "settlement_date": "2026-10-16"}


def seen(fields, typ="block_terms"):
    return Inbound({"A": D(100), "B": D(100)}, {}).receive({"type": typ, "protocol": PROTOCOL, "sender": "X",
                                                            "negotiation": "N", "fields": fields})


def sub(fields, me, them, protocol=PROTOCOL):
    return {"protocol": protocol, "firm_lei": me, "counterparty_lei": them, "fields": seen(fields)["fields"], "settle_place": "DTC"}


BUYER, SELLER = "549300HARROWLANE0001", "549300COPPERLINE0001"
KEYS = {BUYER: b"buyer-key", SELLER: b"seller-key"}


def p03():
    """An ISIN with a wrong check digit is invalid and the message carrying it is rejected."""
    bad = ADR[:-1] + str((int(ADR[-1]) + 1) % 10)
    return (isin_ok("US0378331005") and not isin_ok("US0378331006") and not isin_ok(bad)
            and seen(block_fields(isin=bad)) is None and seen(block_fields()) is not None), {"bad": bad}


def p07():
    """Matching fails when only the reference venue differs."""
    a = sub(block_fields(ref_venue="XNYS"), BUYER, SELLER)
    b = sub(block_fields(ref_venue="XLON", side="SELL"), SELLER, BUYER)
    r = Matcher(KEYS).match(a, b, KEYS[BUYER], KEYS[SELLER])
    return r["status"] == "MISMATCH" and r.get("field") == "ref_venue", {"status": r["status"], "field": r.get("field")}


def p08():
    """Matching fails when the protocol versions differ, even if every binding field is equal."""
    a = sub(block_fields(), BUYER, SELLER)
    b = sub(block_fields(side="SELL"), SELLER, BUYER, protocol="proto-v2.0")
    r = Matcher(KEYS).match(a, b, KEYS[BUYER], KEYS[SELLER])
    return r["status"] == "MISMATCH" and r.get("field") == "protocol version", {"status": r["status"]}


def p13():
    """A change to the firm's limits or authorization changes the controls fingerprint."""
    c = FirmControls(); f0 = c.fingerprint()
    c.limits["max_discount_bps"] = "450"; f1 = c.fingerprint()
    c = FirmControls(); c.authorization["counterparties"].append("PELLAN"); f2 = c.fingerprint()
    return f1 != f0 and f2 != f0, {}


def p06b():
    """The gate computes the pool from the eligible list only: $20M against $100M eligible of $200M gives LTV 20%,
    headroom 5 points, below the 7-point red line."""
    t = {"facility_usd": D(20), "ltv_trigger_pct": D(25), "eligible_investments": ["A"], "cure_business_days": D(10),
         "governing_law": "New York", "valuation_agent": "5493001KJTIIGC8Y1R12", "business_day_calendar": "USNY"}
    g = gate("facility_terms", t, FirmControls(), {"A": D(100), "B": D(100)}, "ALDERROW")
    return g["verdict"] == "FAIL" and g.get("headroom_pts") == "5.0", {"gate": g}


def p14():
    """A discount beyond the 300 bps red line fails the gate."""
    g = gate("block_terms", seen(block_fields(discount="350"))["fields"], FirmControls(), {}, "LOWMOOR")
    ok = gate("block_terms", seen(block_fields(discount="300"))["fields"], FirmControls(), {}, "LOWMOOR")
    return g["verdict"] == "FAIL" and "discount" in g.get("reason", "") and ok["verdict"] == "PASS", {"gate": g}


def p15():
    """A counterparty the firm has not authorized fails the gate."""
    g = gate("block_terms", seen(block_fields())["fields"], FirmControls(), {}, "UNKNOWN")
    return g["verdict"] == "FAIL" and g.get("reason") == "counterparty not authorized", {"gate": g}


# ---------------------------------------------------------------------- two firms (Chapter 11)
def _key(s):
    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(s.encode()).digest())


def pair(extra_b=None):
    reg = Registry(); ka, kb = _key("audit-a"), _key("audit-b")
    reg.register("A", ka.public_key()); reg.register("B", kb.public_key())
    cfg = {"names": {}, "spread_unit": "bps", "calendars": {"USD": "USNY"}, "limits": {}}
    a, b = Firm("A", "A", "LENDER", ka, reg, dict(cfg)), Firm("B", "B", "BORROWER", kb, reg, dict(cfg))
    parties = [{"lei": "A"}, {"lei": "B"}]
    a.load_rulebook(signed_copy(make_rulebook(parties=parties), {"A": ka, "B": kb}))
    b.load_rulebook(signed_copy(make_rulebook(parties=parties, extra=extra_b), {"A": ka, "B": kb}))
    return a, b


def t01():
    """A session does not open when the two signed rulebook copies differ."""
    a, b = pair(extra_b={"definitions": {"cure_days": {"calendar": "GBLO"}}})
    why = open_session(a, b, 0.0)
    return why == "rulebook copies differ" and not a.session_open and not b.session_open, {"why": why}


def t07b():
    """A receipt carries only the message id, the receiver's stamp and its signature."""
    a, b = pair()
    ack = b.receive(a.message("INDICATION", terms={}), 1.0)
    return ack is not None and set(ack) == {"id", "stamp", "sig"}, {"fields": sorted(ack or {})}


def t13():
    """A receipt signed with a key the rulebook does not register is not accepted as delivery."""
    a, b = pair()
    b.key = _key("unregistered")
    out = a.send(b, a.message("INDICATION", terms={}), 1.0)
    return out["status"] == "ACK_UNVERIFIED", {"status": out["status"]}


# ---------------------------------------------------------------------- pricing (Chapter 11)
def q10():
    """Escalation: one lesser alert does not escalate, two lesser alerts in one month do, one material alert does."""
    mo = Monitor(20.0)
    mo.month(13, [20.0], [5.0], None, None, None, True, "r13")             # undercut_response only
    one = len(mo.escalations)
    mo.month(14, [20.0], [1.0], None, None, 4.0, True, "r14")              # dispersion and undercut_response
    two = len(mo.escalations) - one
    mo.month(15, [20.0], [5.0], 3.0, None, None, False, "r15")             # pass_through, material
    mat = len(mo.escalations) - one - two
    return one == 0 and two == 1 and mat == 1, {"one_lesser": one, "two_lesser": two, "material": mat}


# ---------------------------------------------------------------------- institution (Chapter 12)
def institution_checks(e10):
    T0, out = e10.T0, {}
    try:
        hl, cpl, _ = e10.world(); sh, sc, rec = e10.matched(hl, cpl)
        o, oc = e10.offer(hl, "R1", rec, sh, T0); hl.reserve(o, oc, T0)
        out["released"] = hl.send_binding(o, oc, T0)
        out["record_entry"] = any(x["kind"] == "RELEASE_CHECK" and x.get("message_id") == "R1" for x in hl.record.entries)
        hl, cpl, _ = e10.world(); sh, sc, rec = e10.matched(hl, cpl)
        o, oc = e10.offer(hl, "R2", rec, sh, T0); hl.reserve(o, oc, T0)
        hl.send_binding(o, oc, T0)
        hl.desk.incoming_accept("R2", T0 + 3)                               # accepted on the desk, never booked
        hl.stop("N.Ferrante", T0 + 4)
        out["restart_with_unbooked"] = hl.restart(SIG, [], T0 + 60)
        hl, cpl, _ = e10.world(); sh, sc, rec = e10.matched(hl, cpl)
        o, oc = e10.offer(hl, "R3", rec, sh, T0, inputs={"price": {"source_time": T0 - 5.0, "authenticated": True}})
        hl.reserve(o, oc, T0)
        out["stale"] = hl.send_binding(o, oc, T0)
        out["stale_delivered"] = "R3" in hl.gw.delivered
    finally:
        for i in e10.INSTANCES:
            i.close()
        e10.INSTANCES.clear()
    i09 = out["released"] == "RELEASED" and out["record_entry"]
    i14 = out["restart_with_unbooked"] is not None
    i05 = out["stale"] != "RELEASED" and "stale" in str(out["stale"]).lower() and not out["stale_delivered"]
    return i09, i14, i05, out


CHECKS = {"X09": x09, "S08": s08, "S10": s10, "S13": s13, "P03": p03, "P06b": p06b, "P07": p07, "P08": p08,
          "P13": p13, "P14": p14, "P15": p15, "T01": t01, "T07b": t07b, "T13": t13, "Q10": q10}


def run(e10=None):
    r, m = {}, {}
    for k, f in CHECKS.items():
        try:
            r[k], m[k] = f()
        except Exception as e:
            r[k], m[k] = False, {"error": f"{type(e).__name__}: {e}"}
    try:
        e10 = e10 or _load("e10_for_audit_tests", "experiments/e10_institutions.py")
        r["I09"], r["I14"], r["I05"], m["institution"] = institution_checks(e10)
    except Exception as e:
        r["I09"] = r["I14"] = r["I05"] = False; m["institution"] = {"error": f"{type(e).__name__}: {e}"}
    return {"assertions": {k: bool(v) for k, v in r.items()}, "measurements": m}


def report(res):
    a = res["assertions"]
    lines = ["Audit test gaps and explicit assertions", ""] + [f"  {k:5} {'PASS' if v else 'FAIL'}" for k, v in a.items()]
    return "\n".join(lines + ["", f"{sum(a.values())} of {len(a)} pass"]) + "\n"


def digest(res):
    return hashlib.sha256(json.dumps(res, sort_keys=True, default=str).encode()).hexdigest()


if __name__ == "__main__":
    print(report(run()), end="")
