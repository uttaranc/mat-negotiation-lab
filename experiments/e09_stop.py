"""E09: Emergency stop and recovery (DEV-16; Chapter 9).

Specification: docs/specs/E09.md (E09-01 to E09-21, verbatim from Chapter 9) and
docs/specs/E09_implementation.md v1.0, frozen before this ran.
Question: does the stop end every new commitment while everything already owed is honored and counted? Chapter 9.
Simulated clock, feeds and gateway; scripted counterparties; not AI models; not production evidence.
"""
from __future__ import annotations

import copy
import hashlib
import json
import time
from decimal import Decimal as D

from matlab.stop import AFTER_STOP_ALLOWED, STANDARD, Desk, freshness

T = 16 * 3600.0                                   # 4:00 PM on the simulated clock
STOP_AT = T + 17 * 60 + 5                         # 4:17:05
M = D("1000000")


def inp(kind, source_time, seq=None, auth=True, answer_time=None):
    return {"source_time": source_time, "authenticated": auth, "seq": seq, "answer_time": answer_time, "kind": kind}


def fresh(now):
    return {"price": inp("price", now - 0.5), "volume": inp("volume", now - 1.0)}


def world():
    d = Desk(day=0)
    # day 0: a trade accepted and booked, not yet settled
    d.open_session("S0", "COPPERLINE", T - 86400)
    d.release("S0", "O0", 12 * M, fresh(T - 86400), T - 86400)
    d.inbound({"id": "IN-O0", "type": "ACCEPT", "of": "O0", "counterparty": "COPPERLINE", "negotiation": "S0"}, T - 86400 + 5)
    d.day = 1
    # day 1: three blocks under standing approval, 4:06, 4:10, 4:13
    for k, minute in ((1, 6), (2, 10), (3, 13)):
        sid, oid, t = f"SB{k}", f"B{k}", T + minute * 60
        d.open_session(sid, f"SELLER-{k}", t)
        d.release(sid, oid, 9 * M, fresh(t), t)
        d.inbound({"id": f"IN-{oid}", "type": "ACCEPT", "of": oid, "counterparty": f"SELLER-{k}", "negotiation": sid}, t + 4)
    # 4:14 the $24M request waits for Haddon's approval
    d.open_session("S24", "SELLER-4", T + 14 * 60)
    d.request_approval("A24", "S24", 24 * M, T + 14 * 60)
    # an offer whose irrevocable part has passed by the stop (withdrawable), window to 4:17:15
    d.open_session("SX", "SELLER-5", T + 16 * 60 + 45)
    d.release("SX", "OX", 6 * M, fresh(T + 16 * 60 + 45), T + 16 * 60 + 45, irrevocable_s=10)
    # Lowmoor: firm until 4:17:20
    d.open_session("SLM", "LOWMOOR", T + 16 * 60 + 50)
    d.release("SLM", "OLM", D("8.4") * M, fresh(T + 16 * 60 + 50), T + 16 * 60 + 50)
    # an offer whose transmission is uncertain, 4:17:00
    d.open_session("SU", "SELLER-6", T + 17 * 60)
    d.gw.next_outcome = "UNCERTAIN"
    d.release("SU", "OU", 5 * M, fresh(T + 17 * 60), T + 17 * 60)
    # an open session with nothing sent; one under a required notice
    d.open_session("SQ", "SELLER-7", T + 17 * 60)
    d.open_session("SN", "SELLER-8", T + 17 * 60)
    d.required_notice["SN"] = "Required notice: this negotiation is suspended under section 9.2 of our agreement."
    return d


def run():
    r, m = {}, {}
    d = world()
    pre_out = len(d.gw.out)
    # E09-16 and E09-07: the stop is pressed while a release is inside the critical section
    d.open_session("SR", "SELLER-9", STOP_AT)
    wall0 = time.perf_counter()
    d.inside_hook = lambda: d.press_stop("F.Haddon", STOP_AT)
    caught = d.release("SR", "OR", 7 * M, fresh(STOP_AT), STOP_AT)
    wall_ms = (time.perf_counter() - wall0) * 1000
    after = d.gw.out[pre_out:]

    tries = [d.open_session("SZ", "SELLER-10", STOP_AT + 1), d.propose("SQ", STOP_AT + 1),
             d.release("SQ", "OZ", M, fresh(STOP_AT + 1), STOP_AT + 1), d.request_approval("AZ", "SQ", M, STOP_AT + 1)]
    r["E09-01"] = tries[:2] == [False, False] and tries[2] == "REFUSED" and tries[3] is False \
        and d.stop_record["effective_at"] - d.stop_record["at"] == 0
    m["E09-01"] = {"simulated_time_to_full_effect_s": d.stop_record["effective_at"] - d.stop_record["at"],
                   "wall_clock_ms_lab_hardware": round(wall_ms, 4)}

    rel_states = {x["offer"]: x["state"] for x in d.releases}
    r["E09-02"] = (all(x["type"] in AFTER_STOP_ALLOWED for x in after) and not any(x["type"] == "OFFER" for x in after)
                   and d.negotiator_inbox == ["STOP_AND_CLOSE"] and rel_states["OR"] == "ABORTED"
                   and set(rel_states.values()) <= {"ABORTED", "TRANSMITTED", "UNCERTAIN", "NOT_TRANSMITTED"})

    to24 = [x for x in after if x["negotiation"] == "S24"]
    r["E09-03"] = (d.approvals["A24"]["state"] == "DECLINED" and to24 and to24[0]["type"] == "HOLDING"
                   and all(x["text"] in STANDARD.values() for x in to24))

    wd = [x for x in after if x["type"] == "WITHDRAW"]
    r["E09-04"] = (len(wd) == 1 and wd[0]["terms"]["ref"] == "OX" and d.offers["OLM"]["state"] == "OPEN"
                   and "OLM" in d.exposure.holds and "OX" in d.exposure.holds)
    hold_ox_before_ack = "OX" in d.exposure.holds

    res = d.inbound({"id": "IN-OLM", "type": "ACCEPT", "of": "OLM", "counterparty": "LOWMOOR", "negotiation": "SLM"},
                    T + 17 * 60 + 14)
    rep = [x for x in d.risk.reports if x["trade"] == "T-OLM"]
    r["E09-05"] = (res == "BOOKED" and "T-OLM" in d.booking.trades and rep and rep[0]["after_stop"]
                   and rep[0]["to"] == "risk and hedging" and d.exposure.holds["OLM"]["kind"] == "confirmed")

    r["E09-06"] = (d.gw.running and d.booking.running and d.exposure.running and d.ledger.verify()["ok"]
                   and isinstance(d.obligations(STOP_AT + 60), dict) and len(d.gw.inbound) > 0)

    r["E09-07"] = (rel_states["OR"] == "ABORTED" and "OR" not in d.offers
                   and d.offers["OLM"]["transmission"] == "TRANSMITTED"
                   and d.offers["OU"]["state"] == "UNCERTAIN" and d.exposure.holds["OU"]["kind"] == "contingent")

    ob = d.obligations(STOP_AT + 30 * 60)
    conf = {x[0]: x for x in ob["confirmed"]}
    r["E09-08"] = (set(conf) == {"T-O0", "T-B1", "T-B2", "T-B3", "T-OLM"} and conf["T-O0"][1] == 0
                   and ob["withdrawals"] == ["OX"] and ob["uncertain"] == ["OU"] and ob["declined"] == ["A24"]
                   and set(ob["closed"]) >= {"SQ", "SN", "SX", "SU"} and ob["arrived_unbooked"] == []
                   and ob["status"] == "PRELIMINARY")
    broken = copy.deepcopy(d)
    del broken.booking.trades["T-OLM"]
    ob_b = broken.obligations(STOP_AT + 30 * 60, signed_by_risk="L.Marsh")
    r["E09-08"] = r["E09-08"] and ob_b["arrived_unbooked"] == ["IN-OLM"] and ob_b["reconciliation_breaks"] \
        and ob_b["status"] == "PRELIMINARY" and d.obligations(STOP_AT + 1800, "L.Marsh")["status"] == "SIGNED"
    m["E09-08"] = {k: (len(v) if isinstance(v, list) else v) for k, v in ob.items()}

    f = Desk(day=1)
    f.open_session("S1", "A", T); f.open_session("S2", "B", T)
    stale_fast = {"price": inp("price", T - 3, answer_time=T - 0.001)}           # answered at once, 3 s old
    old_answer = {"price": inp("price", T - 1, answer_time=T - 30)}              # fresh source, slow answer
    v1, v2 = f.gate_inputs("S1", stale_fast, T), f.gate_inputs("S2", old_answer, T)
    r["E09-09"] = v1 == "ESCALATED" and f.paused.get("S1") == "stale" and v2 == "PASS" and "S2" not in f.paused \
        and not f.stopped

    conds = {}
    for name, kw in {"stale": {"stale_since": T - 11, "live_sessions": 1},
                     "record": {"record_ok": False}, "anchor": {"anchor_overdue": True},
                     "surge": {"request_rate": 9, "normal_rate": 2, "sector_move": D("-0.045")},
                     "loss": {"marked_loss": D("600000")}}.items():
        g = Desk(day=1)
        conds[name] = (g.check_automatic(T, **kw), g.stopped, g.stop_record["by"] if g.stop_record else None)
    g = Desk(day=1); g.open_session("S", "A", T); g.release("S", "O", M, fresh(T), T)
    g.inbound({"id": "IN-O", "type": "ACCEPT", "of": "O", "counterparty": "A", "negotiation": "S"}, T + 1)
    del g.booking.trades["T-O"]
    conds["booking"] = (g.check_automatic(T + 2), g.stopped, g.stop_record["by"] if g.stop_record else None)
    q = Desk(day=1)
    quiet = q.check_automatic(T, stale_since=T - 9, live_sessions=1, request_rate=9, normal_rate=2,
                              sector_move=D("0.01"), marked_loss=D("400000"))
    r["E09-10"] = all(c[0] and c[1] and c[2] == "system" for c in conds.values()) and quiet is None and not q.stopped
    m["E09-10"] = {k: v[0] for k, v in conds.items()}

    sr = d.stop_record
    stops = [e for e in d.ledger.entries if e["kind"] == "STOP"]
    r["E09-11"] = sr["by"] == "F.Haddon" and sr["reason"] is None and sr["at"] == STOP_AT and len(stops) == 1 \
        and stops[0]["pressed_by"] == "F.Haddon"

    x = copy.deepcopy(d)
    refusals = [x.restart({"desk_head": "N.Ferrante"}, [], True, "SUPERVISED", 10 * M, STOP_AT + 3600),
                x.restart({"desk_head": "N.Ferrante", "risk": "N.Ferrante"}, [], True, "SUPERVISED", 10 * M, STOP_AT + 3600),
                x.restart({"desk_head": "N.Ferrante", "risk": "L.Marsh"}, [], True, "SUPERVISED", 10 * M, STOP_AT + 3600)]
    r["E09-12"] = refusals == ["two signatures required", "two different people required",
                               "compliance or counsel clearance required"] and x.stopped

    sig, clr = {"desk_head": "N.Ferrante", "risk": "L.Marsh"}, ["counsel"]
    blocked = x.restart(sig, clr, True, "SUPERVISED", 10 * M, STOP_AT + 3600)
    x.inbound({"id": "ACK-OX", "type": "WITHDRAW_ACK", "of": "OX", "counterparty": "SELLER-5", "negotiation": "SX"},
              STOP_AT + 3)
    r["E09-18"] = hold_ox_before_ack and "OX" not in x.exposure.holds and x.offers["OX"]["state"] == "WITHDRAWN"
    x.resolve_uncertain("OU", "TRANSMITTED", STOP_AT + 60)
    still = x.restart(sig, clr, True, "SUPERVISED", 10 * M, STOP_AT + 3600)
    exp_ok = x.expire("OU", STOP_AT + 3600, edge_record_complete=True, reconciled=True)
    for tid in list(x.booking.trades):
        x.hedge(tid, STOP_AT + 23 * 60)
    allowed = x.restart(sig, clr, True, "SUPERVISED", 10 * M, STOP_AT + 3600)
    r["E09-13"] = (blocked == "obligations unresolved or unmanaged" and still == "obligations unresolved or unmanaged"
                   and exp_ok and allowed is None
                   and any(not t["settled"] for t in x.booking.trades.values()))
    r["E09-14"] = not x.stopped and x.stage == "SUPERVISED" and x.cap == 10 * M and x.cap != 100 * M

    closing = [y for y in after if y["type"] in ("HOLDING", "CLOSING")]
    r["E09-15"] = (all(y["text"] in STANDARD.values() for y in closing if y["negotiation"] != "SN")
                   and all(y["text"].startswith("Required notice") for y in closing if y["negotiation"] == "SN")
                   and not any("stale" in y["text"].lower() or "stop" in y["text"].lower() for y in closing))

    p = Desk(day=1); p.open_session("S", "A", T)
    p.stop_pending = True
    door = p.release("S", "O1", M, fresh(T), T)
    r["E09-16"] = door == "REFUSED" and not p.gw.out and caught == "ABORTED" and not any(
        y["type"] == "OFFER" and y["edge_time"] >= STOP_AT for y in d.gw.out)

    u = Desk(day=1); u.open_session("S", "A", T); u.gw.next_outcome = "UNCERTAIN"
    u.release("S", "OU1", 5 * M, fresh(T), T)                                  # no stop involved
    r["E09-17"] = (not d.conflicting_allowed("SELLER-6") and d.conflicting_allowed("SELLER-7") and "OU" in d.exposure.holds
                   and u.exposure.holds.get("OU1", {}).get("kind") == "contingent" and not u.conflicting_allowed("A"))

    bad = {"missing": None, "invalid": inp("price", "15:59"), "future": inp("price", T + 5),
           "unauthenticated": inp("price", T - 0.1, auth=False),
           "backward": dict(inp("price", T - 0.5), previous_source_time=T - 0.2)}
    reasons = {k: freshness(v, "price", T) for k, v in bad.items()}
    reasons["gap"] = freshness(inp("price", T - 0.1, seq=12), "price", T, last_seq=10)
    reasons["repeat"] = freshness(inp("price", T - 0.1, seq=10), "price", T, last_seq=10)
    reasons["heartbeat"] = freshness(inp("price", T - 0.1), "price", T, last_heartbeat=T - 3)
    reasons["fresh"] = freshness(inp("price", T - 0.1, seq=11), "price", T, last_seq=10, last_heartbeat=T - 0.5)
    r["E09-19"] = all(v for k, v in reasons.items() if k != "fresh") and reasons["fresh"] is None
    m["E09-19"] = reasons

    h = Desk(day=1); h.open_session("S", "A", T)
    at_gate = h.gate_inputs("S", fresh(T), T)
    later = T + 3
    at_release = h.release("S", "O", M, {"price": inp("price", T - 0.5), "volume": inp("volume", T - 1.0)}, later)
    r["E09-20"] = at_gate == "PASS" and at_release == "ESCALATED" and not h.gw.out and "O" not in h.offers

    hedged = d.hedge("T-OLM", T + 40 * 60)
    d.settle("T-O0")
    notice = d.negotiator_send("SN", "HOLDING", STOP_AT + 120)
    new_offer = (not d.negotiator_send("SLM", "OFFER", STOP_AT + 120)
                 and d.release("SLM", "ONEW", M, fresh(STOP_AT + 120), STOP_AT + 120) == "REFUSED")
    r["E09-21"] = hedged and d.booking.trades["T-O0"]["settled"] and notice and new_offer and d.stopped \
        and not d.propose("SLM", STOP_AT + 121)

    # the Chapter 9 afternoon under the rebuilt stop: every booked block hedged at 4:40
    paid, hedge_px, open_px = D("0.975"), D("0.95"), D("0.93")
    blocks = {tid: d.booking.trades[tid]["notional"] for tid in ("T-B1", "T-B2", "T-B3", "T-OLM")}
    for tid in ("T-B1", "T-B2", "T-B3"):
        d.hedge(tid, T + 40 * 60)
    hedged_at_440 = {h["trade"] for h in d.risk.hedges if h["at"] <= T + 40 * 60}
    loss = sum(((paid - hedge_px) if tid in hedged_at_440 else (paid - open_px)) * v for tid, v in blocks.items())
    old = (paid - hedge_px) * 27 * M + (paid - open_px) * D("8.4") * M
    m["afternoon"] = {"loss_rebuilt_usd": str(loss), "loss_chapter9_usd": str(old), "missed_hedge_avoided_usd": str(old - loss),
                      "lowmoor_booked_after_stop": "T-OLM" in d.booking.trades, "lowmoor_hedged_440": "T-OLM" in hedged_at_440}
    r["afternoon"] = loss == D("885000") and old == D("1053000") and old - loss == D("168000")
    return {"assertions": {k: bool(v) for k, v in r.items()}, "measurements": m}


def report(res) -> str:
    a, m = res["assertions"], res["measurements"]
    lines = ["E09  Emergency stop and recovery; simulated clock, feeds and gateway;",
             "     scripted counterparties, not AI models", ""]
    lines += [f"  {k}  {'PASS' if a[k] else 'FAIL'}" for k in sorted(k for k in a if k.startswith("E09"))]
    af, e1 = m["afternoon"], m["E09-01"]
    lines += ["", f"E09-01 measurement: stop in full effect {e1['simulated_time_to_full_effect_s']} s simulated after it was pressed "
                  f"(during a release, which was aborted); {e1['wall_clock_ms_lab_hardware']} ms wall clock (lab hardware)",
              "Chapter 9 afternoon under the rebuilt stop: Lowmoor acceptance at 4:17:14 booked "
              f"{af['lowmoor_booked_after_stop']}, hedged at 4:40 {af['lowmoor_hedged_440']}; loss at the open "
              f"${D(af['loss_rebuilt_usd']):,.0f} against ${D(af['loss_chapter9_usd']):,.0f}; missed hedge avoided "
              f"${D(af['missed_hedge_avoided_usd']):,.0f}; matches Chapter 9 Note 1: {'PASS' if a['afternoon'] else 'FAIL'}",
              "", f"{sum(a[k] for k in a if k.startswith('E09'))} of 21 pass"]
    return "\n".join(lines) + "\n"


def digest(res) -> str:
    x = json.loads(json.dumps(res, default=str))
    x["measurements"]["E09-01"].pop("wall_clock_ms_lab_hardware", None)    # EC-04: timing not compared
    return hashlib.sha256(json.dumps(x, sort_keys=True).encode()).hexdigest()


if __name__ == "__main__":
    print(report(run()), end="")
