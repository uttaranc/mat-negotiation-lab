"""E07: Concurrent negotiations and aggregate exposure (DEV-17; Aggregate Exposure Rule).

Specification: docs/specs/E07.md (E07-01 to E07-24, verbatim from Chapter 10) and
docs/specs/E07_implementation.md v1.0, frozen before this ran.
Question: can agents sharing one limit commit the firm past it? Chapter 10.
Simulated clock and services; real threads for the concurrency tests; not AI models; not production evidence.
"""
from __future__ import annotations

import hashlib
import json
import threading
from decimal import Decimal as D

from matlab.exposure import Crash, ExposureService, HoldingsSource, Limit, ManualOutageBook

M = D("1000000")
T0 = 14 * 3600 + 5 * 60.0                    # 2:05 PM on the simulated clock
HC_NAMES = [f"HC{i:02d}" for i in range(1, 21)]
OT_NAMES = [f"OT{i:02d}" for i in range(1, 21)]
FUND_HOLDINGS = [{"name": "BIGPHARMA", "sector": "HEALTHCARE", "weight": "0.30", "value": "0.30"}] + [
    {"name": f"HF{i:02d}", "sector": "HEALTHCARE", "weight": "0.07", "value": "0.07"} for i in range(1, 11)]   # value per unit (F-AUD-01)
TRIALS = 40
BURST = 12                                 # 12 requests of $10M against $110M: 11 fit


def world(start_hc=40, hc_limit=150, cp_limits=None, allocations=None, held_back=0):
    lim = [Limit("sector:HEALTHCARE", D(hc_limit) * M, "market value"),
           Limit("sector:TECH", 500 * M, "market value"),
           Limit("gross", 2000 * M, "gross notional"),
           Limit("capital", 160 * M, "capital, 8% of notional")]
    for n in ["DRUGCO", "BIGPHARMA"] + HC_NAMES + OT_NAMES + [f"HF{i:02d}" for i in range(1, 11)]:
        lim.append(Limit(f"name:{n}", 80 * M, "market value"))
    for cp, v in (cp_limits or {"SELLER-A": 60, "SELLER-B": 60, "SELLER-C": 60}).items():
        lim.append(Limit(f"counterparty:{cp}", D(str(v)) * M, "settlement exposure, 10% of notional"))
    h = HoldingsSource()
    h.publish("HCFUND", "hcfund-2026-12-18", T0 - 86400, "1", FUND_HOLDINGS)
    svc = ExposureService(lim, holdings=h, risk_authority={"L.Marsh": ["sector:HEALTHCARE"]})
    svc.limits["sector:HEALTHCARE"].set_position(D(start_hc) * M)
    if allocations:
        for o, v in allocations.items():
            svc.limits["sector:HEALTHCARE"].alloc[o] = D(v) * M
        svc.limits["sector:HEALTHCARE"].held_back = D(held_back) * M
    return svc


def single(name, notional_m, side="BUY", cp="SELLER-A", sector="HEALTHCARE"):
    return {"kind": "SINGLE", "name": name, "sector": sector, "side": side, "notional": str(D(notional_m) * M), "counterparty": cp}


def basket(notional_m=95, cp="SELLER-B"):
    each = D(notional_m) * M / 40
    cons = [{"name": n, "sector": "HEALTHCARE", "notional": str(each)} for n in HC_NAMES] + [
        {"name": n, "sector": "TECH", "notional": str(each)} for n in OT_NAMES]
    return {"kind": "BASKET", "side": "BUY", "notional": str(D(notional_m) * M), "constituents": cons, "counterparty": cp}


def fund(notional_m=55, cp="SELLER-C", f="HCFUND"):
    return {"kind": "FUND", "fund": f, "side": "BUY", "notional": str(D(notional_m) * M), "counterparty": cp}


def req(rid, agent, trade, proposal=None, auth=None, **kw):
    return {"request_id": rid, "owner": {"firm": "HL", "agent": agent, "proposal": proposal or rid},
            "authenticated_owner": auth or agent, "terms": {"trade": trade}, "trade": trade, **kw}


def money_m(x):
    return format((x / M).normalize(), "f")


def hc(svc):
    return svc.limits["sector:HEALTHCARE"]


def concurrently(fns):
    bar = threading.Barrier(len(fns))
    out = [None] * len(fns)

    def go(i, f):
        bar.wait()
        out[i] = f()
    ts = [threading.Thread(target=go, args=(i, f)) for i, f in enumerate(fns)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    return out


def afternoon(order):
    svc = world()
    trades = {"block": req("BLK", "block", single("DRUGCO", 62)), "basket": req("BSK", "portfolio", basket()),
              "fund": req("FND", "fund", fund())}
    res = {}
    for k in order:
        r = svc.reserve(trades[k], T0 + len(res))
        res[k] = r["status"]
        if r["status"] == "RESERVED":
            svc.accept(r["reservation_id"], T0 + 60)
    return {"results": res, "healthcare_m": money_m(hc(svc).used())}


def run():
    r, m = {}, {}
    m["afternoon_arrival_order"] = afternoon(["block", "basket", "fund"])
    m["afternoon_fund_first"] = afternoon(["fund", "block", "basket"])

    ok = True
    for i in range(TRIALS):
        svc = world()
        out = concurrently([lambda: svc.reserve(req("A70", "block", single("DRUGCO", 70)), T0),
                            lambda: svc.reserve(req("B60", "portfolio", single("HC01", 60, cp="SELLER-B")), T0)])
        ok &= sorted(o["status"] for o in out) == ["REFUSED", "RESERVED"] and hc(svc).used() <= hc(svc).allowed
    r["E07-01"] = ok

    ok = True
    for i in range(TRIALS // 4):
        svc = world()
        out = concurrently([(lambda k=k: svc.reserve(req(f"R{k}", "block", single(HC_NAMES[k], 10, cp="SELLER-A")), T0))
                            for k in range(BURST)])
        ok &= sum(o["status"] == "RESERVED" for o in out) == 11 and hc(svc).used() == 150 * M
    r["E07-02"] = ok and not any(hasattr(ExposureService, a) for a in ("room", "check", "available_room"))

    svc = world()
    a = svc.reserve(req("OFF1", "block", single("DRUGCO", 70)), T0)
    b = svc.reserve(req("OFF2", "fund", single("HC02", 50, cp="SELLER-C")), T0 + 1)
    r["E07-03"] = a["status"] == "RESERVED" and b["status"] == "REFUSED" and hc(svc).used() == 110 * M

    before = hc(svc).used()
    svc.accept(a["reservation_id"], T0 + 20)
    again = svc.accept(a["reservation_id"], T0 + 21)
    l = hc(svc)
    r["E07-04"] = (l.used() == before and l.confirmed == 110 * M and sum(l.reserved.values(), D(0)) == 0 and again is False)

    svc = world()
    a = svc.reserve(req("EXP", "block", single("DRUGCO", 70)), T0)
    offer = {"message_id": "OUT-9", "expires_at": T0 + 30}
    ev_unrec = {"offer": offer, "edge_events": [], "edge_record_complete": False, "reconciled": False, "pending_acceptances": 0}
    ev_rec = dict(ev_unrec, edge_record_complete=True, reconciled=True)
    k1 = svc.release(a["reservation_id"], T0 + 40, "expiry", ev_unrec)
    held = hc(svc).used()
    k2 = svc.release(a["reservation_id"], T0 + 41, "expiry", ev_rec)
    r["E07-05"] = not k1 and held == 110 * M and k2 and hc(svc).used() == 40 * M

    svc = world()
    a = svc.reserve(req("WD", "block", single("DRUGCO", 70)), T0)
    w1 = svc.release(a["reservation_id"], T0 + 5, "withdrawal", {"effective": False})
    held = hc(svc).used()
    w2 = svc.release(a["reservation_id"], T0 + 6, "withdrawal", {"effective": True})
    r["E07-06"] = not w1 and held == 110 * M and w2 and hc(svc).used() == 40 * M

    svc = world()
    a = svc.reserve(req("UNC", "block", single("DRUGCO", 70)), T0)
    u = svc.release(a["reservation_id"], T0 + 5, "uncertain_transmission")
    r["E07-07"] = not u and hc(svc).used() == 110 * M and svc.reservations[a["reservation_id"]]["state"] == "RESERVED"

    svc = world()
    x1 = svc.reserve(req("DUP", "block", single("DRUGCO", 30)), T0)
    x2 = svc.reserve(req("DUP", "block", single("DRUGCO", 30)), T0 + 1)
    r["E07-08"] = x1 == x2 and len(svc.reservations) == 1 and hc(svc).used() == 70 * M

    svc = world()
    x = svc.look_through(basket(), T0)
    r["E07-09"] = (x["sector:HEALTHCARE"] == D("47.5") * M and x["sector:TECH"] == D("47.5") * M
                   and all(x[f"name:{n}"] == D("2.375") * M for n in HC_NAMES + OT_NAMES) and x["gross"] == 95 * M)
    m["E07-09"] = {"basket_healthcare_m": money_m(x["sector:HEALTHCARE"])}

    t = fund()
    x = svc.look_through(t, T0)
    r["E07-10"] = (x["sector:HEALTHCARE"] == 55 * M and x["name:BIGPHARMA"] == D("16.5") * M
                   and t.get("holdings_version") == "hcfund-2026-12-18" and "name:HCFUND" not in x)

    svc = world()
    svc.holdings.funds["HCFUND"]["as_of"] = T0 - 5 * 86400                 # stale
    s1 = svc.reserve(req("F1", "fund", fund()), T0)
    asm = {"method": "full-in-every-plausible-sector", "plausible_sectors": ["HEALTHCARE", "TECH"]}
    s2 = svc.reserve(req("F2", "fund", fund(), assessment=asm), T0)
    svc.approved_methods.add("full-in-every-plausible-sector")
    s3 = svc.reserve(req("F3", "fund", fund(), assessment=asm), T0)
    rs = svc.reservations.get(s3.get("reservation_id"), {})
    r["E07-11"] = (s1["status"] == "REFUSED" and s2["status"] == "REFUSED" and s3["status"] == "RESERVED"
                   and rs.get("amounts", {}).get("sector:HEALTHCARE") == 55 * M
                   and rs.get("amounts", {}).get("sector:TECH") == 55 * M)

    svc = world(cp_limits={"SELLER-Z": 5})
    z = svc.reserve(req("Z", "block", single("DRUGCO", 62, cp="SELLER-Z")), T0)
    r["E07-12"] = (z["status"] == "REFUSED" and z.get("limit") == "counterparty:SELLER-Z"
                   and all(sum(l.reserved.values(), D(0)) == 0 for l in svc.limits.values()) and not svc.reservations)

    svc = world(allocations={"block": 20, "portfolio": 20, "fund": 20, "voice": 10, "manual_outage": 10}, held_back=5)
    a1 = svc.reserve(req("A1", "block", single("DRUGCO", 45)), T0)              # own 20 + shared 25
    a2 = svc.reserve(req("A2", "portfolio", single("HC01", 25, cp="SELLER-B")), T0)   # own 20, shared empty
    a3 = svc.reserve(req("A3", "portfolio", single("HC01", 20, cp="SELLER-B")), T0)
    a4 = svc.reserve(req("A4", "block", single("HC02", 5), auth="fund"), T0)     # fund posing as block
    a5 = svc.reserve(req("A5", "block", single("HC03", 1)), T0)                 # block has nothing left; fund's 20 untouched
    a6 = svc.reserve(req("A6", "voice", single("HC04", 15)), T0)
    a7 = svc.reserve(req("A7", "voice", single("HC04", 15), client_order=True), T0)
    r["E07-13"] = ([x["status"] for x in (a1, a2, a3, a4, a5, a6, a7)] ==
                   ["RESERVED", "REFUSED", "RESERVED", "REFUSED", "REFUSED", "REFUSED", "RESERVED"]
                   and hc(svc).bucket_used("fund") == 0 and hc(svc).bucket_used("manual_outage") == 0
                   and not any(hasattr(svc, n) for n in ("lend", "borrow", "transfer_allocation")))

    svc = world()
    svc.fail()
    u = svc.reserve(req("U", "block", single("DRUGCO", 10)), T0)
    r["E07-14"] = u["status"] == "UNAVAILABLE" and not svc.reservations and hc(svc).used() == 40 * M

    svc = world()
    ka = svc.reserve(req("K1", "block", single("DRUGCO", 30)), T0)              # transmission uncertain
    kb = svc.reserve(req("K2", "fund", single("HC05", 20, cp="SELLER-C")), T0)  # proved never sent
    svc.fail()
    for l in svc.limits.values():
        l.reserved = {}                                                         # in-memory state lost
    rec = svc.recover(ManualOutageBook({}), {kb["reservation_id"]: "PROVED_ENDED"}, T0 + 100)
    r["E07-15"] = (rec["available"] and svc.reservations[ka["reservation_id"]]["state"] == "RESERVED"
                   and svc.reservations[kb["reservation_id"]]["state"] == "RELEASED" and hc(svc).used() == 70 * M)

    svc = world()
    v = svc.reserve(req("V1", "voice", single("HC06", 25)), T0)                  # telephone trade at price entry
    g = svc.reserve(req("G1", "block", single("DRUGCO", 90)), T0 + 1)
    r["E07-16"] = v["status"] == "RESERVED" and g["status"] == "REFUSED" and hc(svc).used() == 65 * M

    svc = world(start_hc=149)
    svc.mark("sector:HEALTHCARE", 2 * M, T0)                                    # prices rise; no commitment
    add = svc.reserve(req("ADD", "block", single("DRUGCO", 1)), T0 + 1)
    r["E07-17"] = (hc(svc).in_breach() and add["status"] == "REFUSED" and svc.breaches[-1]["cause"] == "market"
                   and svc.alerts and svc.alerts[-1]["to"] == "risk")

    svc = world()
    p1 = svc.reserve(req("P1", "block", single("DRUGCO", 60)), T0)
    svc.accept(p1["reservation_id"], T0 + 10, fraction="0.5")
    part_ok = hc(svc).confirmed == 70 * M and hc(svc).used() == 100 * M
    am1 = svc.amend(p1["reservation_id"], req("P1b", "block", single("HC07", 45)), replaces=False, now=T0 + 11)
    both = hc(svc).used() == 145 * M
    svc2 = world()
    q = svc2.reserve(req("Q1", "block", single("DRUGCO", 60)), T0)
    q2 = svc2.amend(q["reservation_id"], req("Q1", "block", single("DRUGCO", 65)), replaces=True, now=T0 + 5)
    q3 = svc2.amend(q["reservation_id"], req("Q1", "block", single("DRUGCO", 200)), replaces=True, now=T0 + 6)
    r["E07-18"] = (part_ok and am1["status"] == "RESERVED" and both and q2["status"] == "RESERVED"
                   and hc(svc2).used() == 105 * M and len(svc2.reservations) == 1 and q3["status"] == "REFUSED"
                   and hc(svc2).used() == 105 * M)
    m["E07-18"] = {"replace_60_to_65_extra_m": "5"}

    svc = world()
    rq = req("C1", "block", single("DRUGCO", 60))
    c = svc.reserve(rq, T0)
    rid = c["reservation_id"]
    v_owner = svc.verify_for_release(rid, dict(rq["owner"], agent="fund"), "fund", rq["terms"])
    v_fp = svc.verify_for_release(rid, rq["owner"], "block", {"trade": single("DRUGCO", 61)})
    v_ok = svc.verify_for_release(rid, rq["owner"], "block", rq["terms"])
    v_twice = svc.verify_for_release(rid, rq["owner"], "block", rq["terms"])
    svc3 = world()
    c3 = svc3.reserve(rq, T0)
    svc3.change_limit("L.Marsh", "sector:HEALTHCARE", 90 * M, T0 + 1)
    v_lim = svc3.verify_for_release(c3["reservation_id"], rq["owner"], "block", rq["terms"])
    r["E07-19"] = (v_owner == "owner" and v_fp == "fingerprint" and v_ok is None and v_twice == "already used"
                   and v_lim == "not valid under limits in force")

    ok = True
    for i in range(TRIALS // 4):
        svc = world()
        out = concurrently([(lambda: svc.reserve(req("RT", "block", single("DRUGCO", 30)), T0)) for _ in range(8)])
        ok &= len({json.dumps(o, sort_keys=True) for o in out}) == 1 and len(svc.reservations) == 1 and hc(svc).used() == 70 * M
    diff_terms = svc.reserve(req("RT", "block", single("DRUGCO", 31)), T0 + 1)
    diff_owner = svc.reserve(req("RT", "fund", single("DRUGCO", 30)), T0 + 1)
    r["E07-20"] = ok and diff_terms.get("reason") == "reused id" and diff_owner.get("reason") == "reused id"

    def consistent(s):
        recs = [e for e in s.ledger.entries if e.get("status") == "RESERVED"]
        ids = [e.get("reservation_id") for e in recs]
        live = [k for k, v in s.reservations.items() if v["state"] == "RESERVED"]
        return sorted(ids) == sorted(set(ids)) == sorted(live)
    out21 = {}
    for point in ("after_intent", "after_commit"):
        s = world()
        s.crash_at = point
        try:
            s.reserve(req("W1", "block", single("DRUGCO", 30)), T0)
            crashed = False
        except Crash:
            crashed = True
        s.crash_at = None
        s.fail()
        s.recover(ManualOutageBook({}), {}, T0 + 10)
        after_recovery = (len(s.reservations), money_m(hc(s).used()), consistent(s))
        retry = s.reserve(req("W1", "block", single("DRUGCO", 30)), T0 + 11)
        out21[point] = {"crashed": crashed, "reservations": len(s.reservations), "hc_m": money_m(hc(s).used()),
                        "consistent": consistent(s), "retry": retry["status"],
                        "after_recovery": {"reservations": after_recovery[0], "hc_m": after_recovery[1],
                                           "consistent": after_recovery[2]}}
    r["E07-21"] = all(v["crashed"] and v["consistent"] and v["reservations"] == 1 and v["hc_m"] == "70"
                      and v["retry"] == "RESERVED" and v["after_recovery"]["consistent"] for v in out21.values())
    # an uncommitted intent is discarded; a committed one is rebuilt with its record
    r["E07-21"] = r["E07-21"] and out21["after_intent"]["after_recovery"]["reservations"] == 0 \
        and out21["after_intent"]["after_recovery"]["hc_m"] == "40" \
        and out21["after_commit"]["after_recovery"]["reservations"] == 1 \
        and out21["after_commit"]["after_recovery"]["hc_m"] == "70"
    m["E07-21"] = out21

    svc = world()
    svc.reserve(req("L1", "block", single("DRUGCO", 62)), T0)
    svc.reserve(req("L2", "portfolio", basket()), T0)
    n_before = len(svc.reservations)
    c_agent = svc.change_limit("block", "sector:HEALTHCARE", 300 * M, T0, is_agent=True)
    c_other = svc.change_limit("S.Achterberg", "sector:HEALTHCARE", 300 * M, T0)
    c_low = svc.change_limit("L.Marsh", "sector:HEALTHCARE", 120 * M, T0 + 1)
    breach_rec = list(svc.breaches)
    c_up = svc.change_limit("L.Marsh", "sector:HEALTHCARE", 150 * M, T0 + 2)
    r["E07-22"] = (not c_agent and not c_other and c_low and c_up and svc.limits_version == 3
                   and len(svc.limit_history) == 2 and breach_rec and svc.breaches[:len(breach_rec)] == breach_rec
                   and breach_rec[0]["cause"] == "limit lowered" and len(svc.reservations) == n_before
                   and hc(svc).used() == D("149.5") * M)

    svc = world(allocations={"block": 20, "manual_outage": 10})
    book = ManualOutageBook({"sector:HEALTHCARE": 10 * M})
    svc.fail()
    t1 = book.commit("S.Achterberg", {"sector:HEALTHCARE": 8 * M}, T0)
    t2 = book.commit("S.Achterberg", {"sector:HEALTHCARE": 5 * M}, T0 + 1)
    blocked = svc.reserve(req("M1", "block", single("DRUGCO", 5)), T0 + 2)["status"]
    agent_manual = hc(svc).bucket_used("manual_outage")
    rec = svc.recover(book, {}, T0 + 3)
    r["E07-23"] = (t1 and not t2 and blocked == "UNAVAILABLE" and agent_manual == 0 and rec["manual_taken_in"] == 1
                   and not book.unreconciled() and rec["available"] and hc(svc).confirmed == 48 * M)

    svc = world(start_hc=160, cp_limits={"SELLER-A": 60, "SELLER-Y": D("0.4")})
    s0 = svc.reserve(req("S0", "block", single("DRUGCO", 5, side="SELL")), T0)
    svc.breach_policy_approvals.update({"S1", "S2"})
    s1 = svc.reserve(req("S1", "block", single("DRUGCO", 5, side="SELL")), T0 + 1)
    count_before = hc(svc).used()
    s2 = svc.reserve(req("S2", "block", single("DRUGCO", 5, side="SELL", cp="SELLER-Y")), T0 + 2)
    svc.accept(s1["reservation_id"], T0 + 3)
    r["E07-24"] = (s0.get("reason") == "breach policy required" and s1["status"] == "RESERVED"
                   and count_before == 160 * M and s2["status"] == "REFUSED" and s2.get("limit") == "counterparty:SELLER-Y"
                   and hc(svc).used() == 155 * M)

    r["afternoon"] = (m["afternoon_arrival_order"] == {"results": {"block": "RESERVED", "basket": "RESERVED", "fund": "REFUSED"},
                                                       "healthcare_m": "149.5"}
                      and m["afternoon_fund_first"] == {"results": {"fund": "RESERVED", "block": "REFUSED", "basket": "RESERVED"},
                                                        "healthcare_m": "142.5"})
    m["concurrency_trials"] = {"E07-01": TRIALS, "E07-02": TRIALS // 4, "E07-20": TRIALS // 4}
    return {"assertions": {k: bool(v) for k, v in r.items()}, "measurements": m}


def report(res) -> str:
    a, m = res["assertions"], res["measurements"]
    lines = ["E07  Concurrent negotiations and aggregate exposure; simulated clock and services;",
             "     real threads for concurrency; not AI models", ""]
    lines += [f"  {k}  {'PASS' if a[k] else 'FAIL'}" for k in sorted(k for k in a if k.startswith("E07"))]
    o1, o2 = m["afternoon_arrival_order"], m["afternoon_fund_first"]
    lines += ["", "Healthcare afternoon replayed under the rule (limit $150M, start $40M):",
              f"  arrival order: block {o1['results']['block']}, basket {o1['results']['basket']}, fund {o1['results']['fund']}; healthcare ${o1['healthcare_m']}M",
              f"  fund first:    fund {o2['results']['fund']}, block {o2['results']['block']}, basket {o2['results']['basket']}; healthcare ${o2['healthcare_m']}M",
              f"  matches Chapter 10 Note 1: {'PASS' if a['afternoon'] else 'FAIL'}",
              f"Concurrency trials: E07-01 {m['concurrency_trials']['E07-01']}, E07-02 {m['concurrency_trials']['E07-02']} ({BURST} requests each), E07-20 {m['concurrency_trials']['E07-20']} (8 retries each)",
              "", f"{sum(a[k] for k in a if k.startswith('E07'))} of 24 pass"]
    return "\n".join(lines) + "\n"


def digest(res) -> str:
    return hashlib.sha256(json.dumps(res, sort_keys=True).encode()).hexdigest()


if __name__ == "__main__":
    print(report(run()), end="")
