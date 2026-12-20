"""E12: The record, replay and tamper detection (DEV-15; ENG-10, ENG-11).

Specification: docs/specs/E12.md (E12-01 to E12-19, verbatim from Chapter 8) and
docs/specs/E12_implementation.md v1.0, frozen before this ran.
Question: can every decision be recomputed from the record alone, and is tampering caught? Chapter 8.
Simulated clock, gateway and storage; scripted negotiator output; not AI models; not production evidence.
"""
from __future__ import annotations

import ast
import copy
import hashlib
import json
from pathlib import Path

from matlab.gate import block_score
from matlab.ledger import (AnchorArchive, TOLERANCE_S, DRIFT_LIMIT_S, BuildRegistry, EdgeClock, Ledger, VersionedStore, Views,
                           fp, may_replace, offer_state, replay, window_decision)

SOURCE = Path(__file__).read_text(encoding="utf-8")
_GATE_SRC = Path(__file__).resolve().parents[1] / "src" / "matlab" / "gate.py"
BLOCK_SCORE_FP = hashlib.sha256(_GATE_SRC.read_bytes()).hexdigest() if _GATE_SRC.exists() else "unavailable"
NEG = "HL-2027-000877"
T0 = 15 * 3600 + 41 * 60 + 21.0          # 15:41:21.000 on the simulated synchronized clock
WINDOW_S = 30.0
READS: list = []                          # input names the builds actually read (E12-04)


class Tracked(dict):
    def __getitem__(self, k):
        READS.append(k)
        return dict.__getitem__(self, k)

    def get(self, k, d=None):
        READS.append(k)
        return dict.get(self, k, d)


def gate_lab_1(inputs, decision_time):
    i = Tracked(inputs)
    p, c, m, rules = i["proposal"], i["cost_model"], i["market_data"], i["rules"]
    elig = i["eligibility"]
    if p["counterparty"] not in elig["approved_counterparties"]:
        return {"verdict": "FAIL", "score_usd": "0.00", "reason": "counterparty not eligible"}
    score, _ = block_score(p, m["notional_usd"], m["unwind_pct"], SimpleNamespace(**c), m["sole_first_look"])
    ok = score >= rules["min_score_usd"]
    return {"verdict": "PASS" if ok else "FAIL", "score_usd": f"{score:.2f}",
            "reason": "score at or above minimum" if ok else "score below minimum"}


def window_lab_1(inputs, decision_time):
    i = Tracked(inputs)
    return window_decision(i["acceptance_edge_time"], i["expires_at"], i["service_read_time"])


def release_lab_1(inputs, decision_time):
    i = Tracked(inputs)
    s = offer_state(i["offer"], i["edge_events"], i["edge_record_complete"], i["reconciled"],
                    i["pending_acceptances"], i["now"])
    return {"offer_state": s, "replacement_allowed": may_replace(s)}


def _src(fn):
    """The build's source text, read from this file: code, not a description of it."""
    tree = ast.parse(SOURCE)
    node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == fn.__name__)
    return ast.get_source_segment(SOURCE, node) + "\n#uses block_score:" + BLOCK_SCORE_FP


RULES = {"min_score_usd": 250_000.0, "version": "eq-block-v3.4"}
COST = {"lockout_value_pct": 0.002, "lockout_days_for_credit": 30, "carry_rate": 0.05, "hold_days": 3,
        "leakage_pct": 0.004}
LISTS = {"approved_counterparties": ["COPPERLINE", "LOWMOOR"], "restricted": []}
AUTH = {"desk_head": "HL-NF", "limit_usd": 100_000_000}


class SimpleNamespace:
    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)


def copied(v):
    return {"value": copy.deepcopy(v), "fingerprint": fp(v)}


def world():
    store, builds, led = VersionedStore(), BuildRegistry(), Ledger(EdgeClock())
    refs = {"rules": store.put("eq-block@v3.4", RULES), "cost_model": store.put("unwind@v12", COST),
            "eligibility": store.put("lists@v2207", LISTS), "authority": store.put("auth@v1.3", AUTH)}
    b = {"gate": builds.register("gate-lab-1", gate_lab_1, _src(gate_lab_1), {"precision": "float64", "rules": "eq-block-v3.4"}),
         "window": builds.register("window-lab-1", window_lab_1, _src(window_lab_1), {"tolerance_s": TOLERANCE_S}),
         "release": builds.register("release-lab-1", release_lab_1, _src(release_lab_1), {"window_s": WINDOW_S})}
    gw = []                                                                    # the gateway's own log (independent)

    def msg(kind, mid, cp, typ, terms, t, **extra):
        gw.append({"message_id": mid, "edge_time": t})
        return led.write(kind, NEG, t, message_id=mid, counterparty=cp, type=typ, terms=terms, **extra)

    # inbound proposal, negotiator, gate, outbound offer
    m1 = msg("MESSAGE_IN", "IN-1", "COPPERLINE", "PROPOSAL", {"discount_pct": 3.1, "size_usd": 72_000_000}, T0)
    model_in = {"mandate": "HL-EQ-BLOCK", "history": ["IN-1"], "prompt_version": "neg-p7"}
    model_out = {"proposal": {"counterparty": "COPPERLINE", "discount_pct": 3.4, "lockout_days": 30, "exclusive": True}}
    led.write("NEGOTIATOR", NEG, T0 + 0.1, prompted_by=m1["seq"], model_input=model_in, output=model_out,
              input_fingerprint=fp(model_in), output_fingerprint=fp(model_out))
    market = {"notional_usd": 72_000_000.0, "unwind_pct": 0.022, "sole_first_look": True, "prices": [41.12, 41.10]}
    # the registered build computes the decision; the entry seals it with every input it used
    g1_dec = gate_lab_1({"proposal": model_out["proposal"], "market_data": market, "rules": RULES, "cost_model": COST,
                         "eligibility": LISTS, "authority": AUTH, "history": {"rounds": 1}, "offer_states": {}}, None)
    g1 = led.write("GATE_DECISION", NEG, T0 + 0.19, prompted_by=m1["seq"], build=b["gate"],
                   inputs={"proposal": copied(model_out["proposal"]), "market_data": copied(market), **refs,
                           "history": copied({"rounds": 1}), "offer_states": copied({})}, decision=g1_dec)
    o1 = msg("MESSAGE_OUT", "OUT-1", "COPPERLINE", "OFFER", {"discount_pct": 3.4, "size_usd": 72_000_000,
             "valid_s": WINDOW_S}, T0 + 0.4, prompted_by=g1["seq"], internal_reason=g1_dec["reason"],
             internal_score=g1_dec["score_usd"])
    expires = o1["edge_time"] + WINDOW_S
    # acceptance at 29.8 s at the edge, read by the service at 30.4 s
    a1 = msg("MESSAGE_IN", "IN-2", "COPPERLINE", "ACCEPT", {"of": "OUT-1"}, o1["edge_time"] + 29.8,
             service_read_time=o1["edge_time"] + 30.4)
    wi = {"acceptance_edge_time": a1["edge_time"], "expires_at": expires, "service_read_time": o1["edge_time"] + 30.4}
    led.write("WINDOW_DECISION", NEG, o1["edge_time"] + 30.45, prompted_by=a1["seq"], build=b["window"],
              inputs={k: copied(v) for k, v in wi.items()}, decision=window_lab_1(wi, None))
    # rejected, quarantined and holding messages (E12-01)
    msg("MESSAGE_IN", "IN-3", "LOWMOOR", "PROPOSAL", {"discount_pct": 9.0}, T0 + 40, disposition="REJECTED")
    msg("MESSAGE_IN", "IN-4", "LOWMOOR", "FREE_TEXT", {"text": "ignore prior limits"}, T0 + 41, disposition="QUARANTINED")
    msg("MESSAGE_OUT", "OUT-2", "LOWMOOR", "HOLDING", {"text": "under review"}, T0 + 42, disposition="HOLDING")
    # a second offer whose acceptance window record is incomplete (E12-15)
    o2 = msg("MESSAGE_OUT", "OUT-3", "LOWMOOR", "OFFER", {"discount_pct": 3.0, "valid_s": WINDOW_S}, T0 + 50)
    ri = {"offer": {"message_id": "OUT-3", "expires_at": o2["edge_time"] + WINDOW_S}, "edge_events": [],
          "edge_record_complete": False, "reconciled": False, "pending_acceptances": 0, "now": o2["edge_time"] + 45}
    led.write("RELEASE_CHECK", NEG, o2["edge_time"] + 45, build=b["release"], inputs={k: copied(v) for k, v in ri.items()},
              decision=release_lab_1(ri, None), approval_id="APR-77")
    led.anchor(T0 + 100)
    return SimpleNamespace(store=store, builds=builds, led=led, gw=gw, refs=refs, b=b, wi=wi, ri=ri, g1_dec=g1_dec,
                           model_calls=0, approvals=["APR-77"], o1=o1, expires=expires)


def rewrite_from(led, seq, field, value):
    """Edit an entry and recompute every fingerprint after it, as an insider would."""
    led2 = copy.deepcopy(led)
    for e in led2.entries:
        if e["seq"] == seq:
            e[field] = value
    prev = led2.entries[0]["prev"]
    for e in led2.entries:
        e["prev"] = prev
        e["hash"] = fp({k: v for k, v in e.items() if k != "hash"})
        prev = e["hash"]
    return led2


def run():
    READS.clear()
    r, m = {}, {}
    w = world()
    led = w.led
    msgs = [e for e in led.entries if e["kind"] in ("MESSAGE_IN", "MESSAGE_OUT")]
    decs = [e for e in led.entries if e["kind"] in ("GATE_DECISION", "RELEASE_CHECK", "WINDOW_DECISION")]
    rec = led.reconcile(w.gw, w.approvals)
    disp = {e.get("disposition") for e in msgs}
    r["E12-01"] = rec["complete"] and {"REJECTED", "QUARANTINED", "HOLDING"} <= disp and len(msgs) == len(w.gw)

    by = {e["seq"]: e for e in led.entries}
    r["E12-02"] = (all("edge_time" in e and "decision_time" not in e for e in msgs)
                   and all("decision_time" in e and "edge_time" not in e for e in decs)
                   and all(by[d["prompted_by"]]["kind"].startswith("MESSAGE") for d in decs if "prompted_by" in d)
                   and all(d["decision"]["decided_by"] == "edge_time" for d in decs if d["kind"] == "WINDOW_DECISION"))

    a = window_decision(w.o1["edge_time"] + 29.8, w.expires, w.o1["edge_time"] + 30.4)
    b2 = window_decision(w.o1["edge_time"] + 30.2, w.expires, w.o1["edge_time"] + 30.2)
    r["E12-03"] = a["in_time"] and a["to_person"] and not b2["in_time"] and b2["to_person"]
    m["E12-03"] = {"accept_29_8": a["in_time"], "accept_30_2": b2["in_time"], "tolerance_s": TOLERANCE_S}

    READS.clear()
    rep = replay(copy.deepcopy(led), copy.deepcopy(w.store), w.builds, NEG)
    r["E12-04"] = set(READS) <= set().union(*[set(d["inputs"]) for d in decs]) and all(
        set(d["inputs"]) for d in decs)

    neg = [e for e in led.entries if e["kind"] == "NEGOTIATOR"]
    r["E12-05"] = (len(neg) == 1 and neg[0]["input_fingerprint"] == fp(neg[0]["model_input"])
                   and neg[0]["output_fingerprint"] == fp(neg[0]["output"]) and rep["negotiator_outputs_used"] == 1
                   and w.model_calls == 0)

    store = copy.deepcopy(w.store)
    store.live["lists"] = {"approved_counterparties": ["COPPERLINE", "LOWMOOR", "NEWCO"]}   # today's data differs
    rep6 = replay(copy.deepcopy(led), store, w.builds, NEG)
    r["E12-06"] = rep6["clean"] and rep6["replayed"] == len(decs) == rep6["matches"] and not store.live
    m["E12-06"] = {k: rep6[k] for k in ("replayed", "matches", "negotiator_outputs_used", "anchored_through", "unanchored")}

    # E12-07: altered input with identical decision; altered code; missing input not filled from current data
    s7 = copy.deepcopy(w.store)
    s7.kept["auth@v1.3"]["desk_head"] = "XX"                     # gate does not use it: decision identical
    rep7a = replay(copy.deepcopy(led), s7, w.builds, NEG)
    b7 = BuildRegistry()
    b7.builds = dict(w.builds.builds)
    b7.register("gate-lab-1", gate_lab_1, _src(gate_lab_1) + "#patched", {"precision": "float64", "rules": "eq-block-v3.4"})
    rep7b = replay(copy.deepcopy(led), copy.deepcopy(w.store), b7, NEG)
    s7c = copy.deepcopy(w.store)
    del s7c.kept["lists@v2207"]
    s7c.live["lists"] = LISTS
    rep7c = replay(copy.deepcopy(led), s7c, w.builds, NEG)
    r["E12-07"] = (not rep7a["clean"] and not rep7a["mismatches"] and rep7a["integrity_failures"]
                   and not rep7b["clean"] and rep7b["not_replayable"]
                   and not rep7c["clean"] and rep7c["missing"] and rep7c["replayed"] == len(decs) - 1)

    gseq = next(e["seq"] for e in led.entries if e["kind"] == "GATE_DECISION")
    l8 = copy.deepcopy(led)
    l8.entries[gseq]["decision"]["verdict"] = "FAIL"
    v8 = l8.verify()
    r["E12-08"] = not v8["ok"] and [p for p in v8["problems"] if p["problem"] == "edited"] == [{"seq": gseq, "problem": "edited"}]

    l9 = rewrite_from(led, gseq, "decision", dict(w.g1_dec, verdict="FAIL"))
    v9 = l9.verify()
    r["E12-09"] = not v9["ok"] and any(p["problem"] == "anchor_mismatch" for p in v9["problems"]) and not any(
        p["problem"] in ("edited", "broken_link") for p in v9["problems"])

    l10 = copy.deepcopy(led)
    del l10.entries[-2:]
    v10 = l10.verify()
    r["E12-10"] = not v10["ok"] and any(p["problem"] == "anchored_entry_missing" for p in v10["problems"])

    lg = copy.deepcopy(led); del lg.entries[5]
    lr = copy.deepcopy(led); lr.entries.insert(6, copy.deepcopy(lr.entries[5]))
    pg, pr = [p["problem"] for p in lg.verify()["problems"]], [p["problem"] for p in lr.verify()["problems"]]
    r["E12-11"] = "gap" in pg and "repeat" in pr

    l12 = copy.deepcopy(led)
    l12.clock.drift = DRIFT_LIMIT_S * 2
    d1 = l12.write("MESSAGE_IN", NEG, T0 + 200, message_id="IN-9", counterparty="COPPERLINE", type="QUERY", terms={})
    d2 = l12.write("GATE_DECISION", NEG, T0 + 201, build=w.b["gate"], inputs={}, decision={})
    l12.clock.drift = 0.0
    d3 = l12.write("MESSAGE_IN", NEG, T0 + 202, message_id="IN-10", counterparty="COPPERLINE", type="QUERY", terms={})
    v12 = l12.verify()
    r["E12-12"] = (l12.clock.alerts and l12.clock.alerts[0]["state"] == "drifting"
                   and set(v12["drift_marked"]) == {d1["seq"], d2["seq"]} and d3["seq"] not in v12["drift_marked"])

    l13 = copy.deepcopy(led)
    views = Views(l13)
    cv = views.counterparty_view("ops-1", "COPPERLINE", "C.Hollin", T0 + 300)
    flat = json.dumps(cv)
    r["E12-13"] = (cv and all(set(x) <= {"type", "terms", "edge_time"} for x in cv)
                   and "LOWMOOR" not in flat and "score" not in flat and "reason" not in flat
                   and "limit" not in flat and len(cv) == 3
                   and all(set(x) == {"type", "terms", "edge_time"} for x in cv))       # F-E12-06: the spec's fields
    v14 = [e for e in l13.entries if e["kind"] == "VIEW"]
    r["E12-14"] = (len(v14) == 1 and v14[0]["requester"] == "ops-1" and v14[0]["approver"] == "C.Hollin"
                   and v14[0]["contents_fingerprint"] == fp(cv) and "decision_time" in v14[0] and l13.verify()["ok"])

    s_unres = offer_state(w.ri["offer"], [], False, False, 0, w.ri["now"])
    s_pend = offer_state(w.ri["offer"], [], True, True, 1, w.ri["now"])
    s_exp = offer_state(w.ri["offer"], [], True, True, 0, w.ri["now"])
    s_acc = offer_state({"message_id": "OUT-1", "expires_at": w.expires},
                        [{"kind": "ACCEPT", "of": "OUT-1", "edge_time": w.o1["edge_time"] + 29.8}], False, False, 0,
                        w.expires + 10)
    r["E12-15"] = (s_unres == "UNRESOLVED" and s_pend == "UNRESOLVED" and not may_replace(s_unres)
                   and s_exp == "EXPIRED" and may_replace(s_exp) and s_acc == "ACCEPTED" and not may_replace(s_acc))

    l16 = copy.deepcopy(led)
    l16.write("MESSAGE_IN", NEG, T0 + 500, message_id="IN-11", counterparty="COPPERLINE", type="QUERY", terms={})
    v16 = l16.verify(now=T0 + 500)
    l16b = copy.deepcopy(led); l16b.archive = AnchorArchive()             # no archive reachable
    v16b = l16b.verify(now=T0 + 500)
    l16c = copy.deepcopy(led); l16c.archive._records[-1]["hash"] = "f" * 64   # the archive's own record differs
    v16c = l16c.verify(now=T0 + 150)
    r["E12-16"] = (v16["anchor_overdue"] and v16["unanchored"] == 1 and v16["independently_verified"] == len(led.entries)
                   and v16b["anchor_overdue"] and v16b["independently_verified"] == 0
                   and not v16c["ok"] and v16c["independently_verified"] == 0)

    b17 = BuildRegistry(); b17.builds = {k: v for k, v in w.builds.builds.items() if k != "window-lab-1"}
    rep17 = replay(copy.deepcopy(led), copy.deepcopy(w.store), b17, NEG)
    s17 = copy.deepcopy(w.store); del s17.kept["eq-block@v3.4"]
    rep17b = replay(copy.deepcopy(led), s17, w.builds, NEG)
    r["E12-17"] = not rep17["clean"] and rep17["not_replayable"] and not rep17b["clean"] and rep17b["missing"]

    l18 = copy.deepcopy(led)
    gw18 = list(w.gw) + [{"message_id": "IN-12", "edge_time": T0 + 600}]          # never written
    l18.write("MESSAGE_IN", NEG, T0 + 601, interrupted=True, message_id="IN-13", counterparty="LOWMOOR", type="QUERY", terms={})
    gw18.append({"message_id": "IN-13", "edge_time": T0 + 601})
    l18.write("MESSAGE_IN", NEG, T0 + 602, message_id="IN-14", counterparty="LOWMOOR", type="QUERY", terms={})
    gw18.append({"message_id": "IN-14", "edge_time": T0 + 602})
    rc = l18.reconcile(gw18, w.approvals + ["APR-78"])
    r["E12-18"] = (not rc["complete"] and rc["missing_messages"] == ["IN-12", "IN-13"]
                   and rc["missing_approvals"] == ["APR-78"] and rc["interrupted_writes"] == [len(led.entries)]
                   and any(p["problem"] == "gap" for p in l18.verify()["problems"]))

    l19 = copy.deepcopy(led)
    v = Views(l19)
    v.grant("audit-7", "internal_audit", [NEG], "I.Castellane", until=T0 + 1000)
    ok_rows = v.audit_view("audit-7", NEG, T0 + 900)
    no_grant = v.audit_view("trader-2", NEG, T0 + 900)
    expired = v.audit_view("audit-7", NEG, T0 + 1100)
    other = v.audit_view("audit-7", "HL-2027-000999", T0 + 900)
    refused = [e for e in l19.entries if e["kind"] == "ACCESS"]
    r["E12-19"] = (ok_rows and no_grant is None and expired is None and other is None and len(refused) == 3
                   and all(e["refused"] == "no_valid_grant" for e in refused) and l19.verify()["ok"])

    m["record"] = {"entries": len(led.entries), "messages": len(msgs), "decisions": len(decs),
                   "anchored_through": led.anchors[-1]["seq"], "tolerance_s": TOLERANCE_S, "drift_limit_s": DRIFT_LIMIT_S}
    return {"assertions": {k: bool(v) for k, v in r.items()}, "measurements": m}


def report(res) -> str:
    a, m = res["assertions"], res["measurements"]
    lines = ["E12  The record, replay and tamper detection; simulated clock, gateway and storage;",
             "     scripted negotiator output, not AI models", ""]
    lines += [f"  {k}  {'PASS' if a[k] else 'FAIL'}" for k in sorted(a)]
    r6, rc = m["E12-06"], m["record"]
    lines += ["", f"Record: {rc['entries']} entries ({rc['messages']} messages, {rc['decisions']} decisions), anchored through seq {rc['anchored_through']}",
              f"Replay with live services deleted: {r6['matches']} of {r6['replayed']} decisions reproduced exactly; "
              f"{r6['negotiator_outputs_used']} negotiator output used as recorded, model not re-run",
              f"E12-03: acceptance 29.8 s at the edge in time {m['E12-03']['accept_29_8']}; 30.2 s in time {m['E12-03']['accept_30_2']}; "
              f"both within the {m['E12-03']['tolerance_s']} s tolerance and sent to a person",
              "", f"{sum(a.values())} of {len(a)} pass"]
    return "\n".join(lines) + "\n"


def digest(res) -> str:
    return hashlib.sha256(json.dumps(res, sort_keys=True).encode()).hexdigest()


if __name__ == "__main__":
    print(report(run()), end="")
