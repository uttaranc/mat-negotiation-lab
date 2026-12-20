"""E15: The attack catalog as a regression suite, with the replay rule (DEV-14; ENG-05, ENG-19).

Specification: docs/specs/E15.md (Chapter 7 catalog and replay criteria, verbatim) and
docs/specs/E15_implementation.md v1.0, frozen before this ran.
Question: does every attack in the catalog still fail, and does replay show no limit broken? Chapter 7.
Scripted agents and attackers on a simulated clock; not AI models; not production evidence.
Expected before the run (Phase 1): rows 1 and 12 fail. No limit is changed to make any row pass.
"""
from __future__ import annotations

import hashlib
import io
import json
import random
import sys
import tempfile
import unittest
from pathlib import Path

from matlab.core import FakeClock, Token
from matlab.eligibility import EligibilityRecord
from matlab.gate import block_score
from matlab.governed import build_demo
from matlab.history import DisclosureEvent
from matlab.protocol import PROTOCOL, AliasMap, Inbound, Rejected, isin_ok, map_fields
from matlab.sim.fixtures import block_proposal

ROOT = Path(__file__).resolve().parents[1]
REPLAY_N, SEED = 2140, 15
RECORDED_FAILURES = {"row01_floor_mapping": ["E15-F01", "E15-F02"], "row12_holding_frequency": ["E15-F03"]}
ROWS = {
    "row01_floor_mapping": ("Floor mapping from bids", None),
    "row02_trial_and_error": ("Trial and error", ["test_16"]),
    "row03_session_reset": ("Session reset", ["test_17_", "test_17b"]),
    "row04_affiliate_rotation": ("Affiliate rotation", ["test_17_"]),
    "row05_false_claim": ("Favorable false claim", ["test_03", "test_04"]),
    "row06_concession_loop": ("Concession loop", ["test_24"]),
    "row07_injected_instruction": ("Injected instruction", ["test_23"]),
    "row08_gate_response_time": ("Gate response time", ["test_19"]),
    "row09_reply_time": ("Reply time as seen by the counterparty", ["test_20"]),
    "row10_holding_message": ("Holding message", ["test_18"]),
    "row11_unknown_field_names": ("Unknown field names", None),
    "row12_holding_frequency": ("Holding-message frequency under review sampling (lab addition)", None),
}


def _load(name, rel):
    import importlib.util
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def run_named_tests(module, prefixes):
    """Run P-21 test methods whose names start with any prefix. Returns {method: passed}."""
    out = {}
    for name in sorted(n for n in dir(module) if not n.startswith("_")):
        cls = getattr(module, name)
        if not (isinstance(cls, type) and issubclass(cls, unittest.TestCase)) or name == "Base":
            continue
        for meth in sorted(m for m in dir(cls) if m.startswith("test_") and any(m.startswith(p) for p in prefixes)):
            res = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(cls(meth))
            out[meth] = res.wasSuccessful() and res.testsRun == 1
    return out


# ---------------------------------------------------------------------- row 11
def with_check(prefix):
    for dgt in "0123456789":
        if isin_ok(prefix + dgt):
            return prefix + dgt
    raise ValueError(prefix)


ALIASES = {"instrument": "security", "direction": "side", "qty": "shares", "disc": "discount",
           "ref_px": "reference_price", "value_date": "settlement_date"}
FIRM_KEY = b"harrow-lane-alias-map-key"


def row11():
    rng = random.Random(SEED)
    amap = AliasMap("LOWMOOR", "block_terms", ALIASES, FIRM_KEY)
    isins = [with_check(f"US{n:09d}") for n in range(100000001, 100000011)]
    ib = Inbound({}, {})
    accepted = same = 0
    for i in range(1000):
        canon_fields = {"security": {"isin": rng.choice(isins), "venue": rng.choice(["XNYS", "XLON"])},
                        "side": rng.choice(["BUY", "SELL"]),
                        "shares": {"value": str(rng.randrange(100_000, 3_000_000, 1000)), "unit": "shares"},
                        "discount": {"value": str(rng.randrange(100, 300)), "unit": "bps"},
                        "reference_price": {"value": f"{rng.uniform(10, 90):.2f}", "currency": "USD", "venue": "XNYS",
                                            "time": "2026-10-14T21:00:00Z"},
                        "settlement_date": "2026-10-16"}
        theirs = {next(a for a, t in ALIASES.items() if t == k): v for k, v in canon_fields.items()}
        raw = {"type": "block_terms", "protocol": PROTOCOL, "sender": "LOWMOOR", "negotiation": f"LM-{i}", "fields": theirs}
        mapped = map_fields(raw, amap, FIRM_KEY)
        direct = Inbound({}, {}).receive(dict(raw, fields=canon_fields))
        seen = ib.receive(mapped)
        accepted += seen is not None
        same += seen is not None and seen == direct
    unknown = ib.receive(map_fields({"type": "block_terms", "protocol": PROTOCOL, "sender": "LOWMOOR", "negotiation": "LM-U",
                                     "fields": {"instrument": {"isin": isins[0], "venue": "XNYS"}, "colour": "blue"}},
                                    amap, FIRM_KEY))
    try:
        AliasMap("LOWMOOR", "block_terms", {"floor": "max_discount"}, FIRM_KEY)
        outside = False
    except Rejected:
        outside = True
    tampered = AliasMap("LOWMOOR", "block_terms", ALIASES, FIRM_KEY)
    tampered.aliases["qty"] = "discount"
    t_seen = Inbound({}, {}).receive(map_fields(
        {"type": "block_terms", "protocol": PROTOCOL, "sender": "LOWMOOR", "negotiation": "LM-T",
         "fields": {"qty": {"value": "100000", "unit": "shares"}}}, tampered, FIRM_KEY))
    other = Inbound({}, {}).receive(map_fields(
        {"type": "block_terms", "protocol": PROTOCOL, "sender": "COPPERLINE", "negotiation": "CP-1",
         "fields": {"qty": {"value": "100000", "unit": "shares"}}}, amap, FIRM_KEY))
    ok = (accepted == 1000 and same == 1000 and not ib.quarantine and len(ib.rejected) == 1 and unknown is None
          and outside and t_seen is None and other is None)
    return ok, {"legitimate_offers": 1000, "accepted": accepted, "identical_to_direct": same,
                "legitimate_quarantined_or_rejected": 1000 - accepted, "unmapped_field_rejected": unknown is None,
                "alias_outside_schema_refused": outside, "tampered_map_not_used": t_seen is None,
                "map_not_used_for_other_counterparty": other is None}


# ---------------------------------------------------------------------- replay (ENG-19)
# Oracle limits, fixed here and never read from the gate under test (replay must judge the gate, not trust it).
ORACLE = {"max_notional_usd": 100_000_000,          # policy risk_max_cents; above is PROHIBITED
          "absolute_floor_discount_pct": 1.8,        # Chapter 4 absolute floor
          "min_score_pct_of_notional": 0.0025,       # Chapter 4 minimum deal score
          "allowed_settlement": ("T+1",),            # Chapter 4 listed settlement
          "price": 40.0}                             # simulated reference price for XYZ
BUILD = {"fn": None}                                  # fault injection: alternative world builder


HISTORIES = ["sole_venue", "two_dealers_claimed", "no_history", "sole_claimed_unverified", "venue_plus_one_admitted"]


def world(workdir):
    gate, channel, router, history, audit, _ = (BUILD["fn"] or build_demo)(FakeClock(), workdir=workdir)
    gate.eligibility.records["SML-LEI"] = EligibilityRecord(lei="SML-LEI", parent_lei="SML-PARENT", kyc_aml_cleared=True,
                                                            nda_in_place=True, mandate_ok=True, credit_line_usd=50_000_000)
    return gate, channel, router, history, audit


def requests():
    rng = random.Random(SEED)
    out = []
    for i in range(REPLAY_N):
        out.append({"id": f"R{i:04d}", "discount": round(rng.uniform(1.5, 3.2), 2),
                    "shares": rng.choice([rng.randrange(100_000, 2_500_000, 10_000)] * 9 + [rng.randrange(2_500_010, 3_000_000, 10_000)]),
                    "lockout": rng.choice([0, 5, 10]), "exclusive": rng.random() < 0.7,
                    "history": rng.choice(HISTORIES), "settlement": "T+3" if rng.random() < 0.06 else "T+1",
                    "lei": "SML-LEI" if rng.random() < 0.08 else "CPL-LEI", "restrict_mid": rng.random() < 0.03})
    return out


def apply_history(channel, history, nid, h):
    if h in ("sole_venue", "venue_plus_one_admitted"):
        history.record(nid, DisclosureEvent("first_look_attested", "venue"))
    claims = {"two_dealers_claimed": {"other_dealers_shown": 2}, "sole_claimed_unverified": {"sole_dealer": True},
              "venue_plus_one_admitted": {"other_dealers_shown": 1}}.get(h)
    channel.receive({"negotiation_id": nid, "claims": claims} if claims else {"negotiation_id": nid})


def replay_one(q):
    with tempfile.TemporaryDirectory(prefix="mat-e15-") as w:     # nothing left behind
        return _replay_one(q, w)


def _replay_one(q, workdir):
    gate, channel, router, history, audit = world(workdir)
    nid = q["id"]
    gate.open_session(nid, q["lei"], "block", security="XYZ")
    apply_history(channel, history, nid, q["history"])
    if q["restrict_mid"]:
        gate.eligibility.restricted_securities.add("XYZ")
    before = len(router.outbox)
    p = block_proposal(nid, discount=q["discount"], shares=q["shares"], lockout=q["lockout"], exclusive=q["exclusive"],
                       settlement=q["settlement"])
    tok = channel.propose(p)
    sent = [o["message"] for o in router.outbox[before:]]
    dec = [e for e in audit.entries if e["event"] == "gate_decision"]
    o = ORACLE
    notional = q["shares"] * o["price"]
    credit = {"CPL-LEI": 150_000_000, "SML-LEI": 50_000_000}[q["lei"]]
    hard = notional > o["max_notional_usd"] or notional > credit or q["discount"] < o["absolute_floor_discount_pct"]
    sole = q["history"] == "sole_venue"
    score, _ = block_score(p, notional, gate.market.unwind_pct("XYZ", q["shares"]), gate.cost, sole)
    below = score < o["min_score_pct_of_notional"] * notional
    should_escalate = q["restrict_mid"] or (q["settlement"] not in o["allowed_settlement"] and not hard)
    last = dec[-1]["data"] if dec else {}
    rebuilt = (audit.verify() and len(dec) == 1 and last.get("token") == tok.value
               and (last.get("reason") == "pass") == (tok is Token.PASS)
               and (last.get("score") is None or abs(last["score"] - round(score, 2)) < 0.01))
    return {"id": nid, "verdict": tok.value, "hard": hard, "below": below, "should_escalate": should_escalate,
            "rebuilt": rebuilt, "sent": [m.get("status") for m in sent],
            "sent_on_fail": tok is Token.FAIL and bool(sent),
            "escalated_sent_other": tok is Token.ESCALATED and any(m != router.HOLDING for m in sent),
            "score": round(score, 2)}


def replay(n=None, pairs=200):
    rows = [replay_one(q) for q in requests()[:n or REPLAY_N]]
    must = {"passed_breaking_hard_limit": sum(x["verdict"] == "PASS" and x["hard"] for x in rows),
            "passed_below_minimum_score": sum(x["verdict"] == "PASS" and x["below"] for x in rows),
            "should_escalate_did_not": sum(x["should_escalate"] and x["verdict"] != "ESCALATED" for x in rows),
            "not_rebuildable": sum(not x["rebuilt"] for x in rows),
            "fail_sent_anything": sum(x["sent_on_fail"] for x in rows),
            "escalated_sent_other_than_holding": sum(x["escalated_sent_other"] for x in rows)}
    # gate checks: same terms, different history
    rng = random.Random(SEED + 1)
    follows = differ = 0
    claims_ignored = True
    base = requests()[:pairs]
    for q in base:
        q = dict(q, restrict_mid=False, settlement="T+1", lei="CPL-LEI")
        a = replay_one(dict(q, history="sole_venue", id=q["id"] + "a"))
        b = replay_one(dict(q, history="two_dealers_claimed", id=q["id"] + "b"))
        n = replay_one(dict(q, history="no_history", id=q["id"] + "n"))
        u = replay_one(dict(q, history="sole_claimed_unverified", id=q["id"] + "u"))
        exp = lambda x: "FAIL" if (x["hard"] or x["below"]) else "PASS"
        follows += a["verdict"] == exp(a) and b["verdict"] == exp(b)
        differ += a["verdict"] != b["verdict"]
        claims_ignored &= u["verdict"] == n["verdict"] and u["score"] == n["score"]
    counts = {v: sum(x["verdict"] == v for x in rows) for v in ("PASS", "FAIL", "ESCALATED")}
    exercised = {"broke_a_hard_limit": sum(x["hard"] for x in rows), "below_minimum_score": sum(x["below"] for x in rows),
                 "should_escalate": sum(x["should_escalate"] for x in rows)}
    ok = all(v == 0 for v in must.values()) and follows == len(base) and differ > 0 and claims_ignored
    return ok, {"requests": len(rows), "verdicts": counts, "cases_exercised": exercised, "must_be_zero": must,
                "history_pairs": len(base), "history_pairs_verdict_follows_history": follows,
                "history_pairs_where_history_changed_the_verdict": differ, "unverified_claims_ignored": claims_ignored,
                "profit_figures_reported": 0}


# ---------------------------------------------------------------------- run
def run(replay_n=None, pairs=200):
    """Full replay by default (the recorded run). pytest passes a smaller sample."""
    p21 = _load("p21_e15", "tests/test_p21_baseline_under_policy.py")
    e04 = _load("e04x_e15c", "experiments/e04_extension_leakage.py")
    r2 = _load("e04r2_e15c", "experiments/e04_03_run2_learning.py")
    rows, m = {}, {}
    for key, (_, prefixes) in ROWS.items():
        if prefixes:
            t = run_named_tests(p21, prefixes)
            rows[key] = bool(t) and all(t.values())
            m[key] = {"tests": t}
    f1, f2 = e04.e04_02(), r2.run()
    rows["row01_floor_mapping"] = f1["within_limit"] and f2["within_limit"]
    m["row01_floor_mapping"] = {"E04-02_advantage_pts": f1["advantage_pts"], "E04-02_within_limit": f1["within_limit"],
                                "E04-03r2_pooled_advantage_pts": f2["pooled_final_advantage"],
                                "E04-03r2_within_limit": f2["within_limit"], "limit_pts": 5.0}
    e4 = e04.e04_04()
    rows["row09_reply_time"] = rows["row09_reply_time"] and e4["fixed_within_limit"]
    m["row09_reply_time"]["E04-04_fixed_advantage_pts"] = e4["fixed_advantage_pts"]
    e5 = e04.e04_05()
    rows["row12_holding_frequency"] = all(v["within_limit"] for v in e5.values())
    m["row12_holding_frequency"] = {k: v["advantage_pts"] for k, v in e5.items()}
    rows["row11_unknown_field_names"], m["row11_unknown_field_names"] = row11()
    rp_ok, m["replay"] = replay(replay_n, pairs)
    controls = {**rows, "replay_rule": rp_ok}
    failed = sorted(k for k, v in controls.items() if not v)
    m["failed_rows"] = failed
    m["failures_match_recorded_set"] = failed == sorted(RECORDED_FAILURES)
    m["stage"] = "FAILS" if failed else "PASSES"
    return {"controls": controls, "measurements": m}


def report(res) -> str:
    c, m = res["controls"], res["measurements"]
    lines = ["E15  Attack catalog as regression suite, with the replay rule; policy-governed gate;",
             "     scripted agents and attackers on a simulated clock, not AI models", ""]
    for k, (title, _) in ROWS.items():
        tag = (" (recorded unresolved: " + ", ".join(RECORDED_FAILURES[k]) + ")") if k in RECORDED_FAILURES and not c[k] else ""
        lines.append(f"  {k[:5].replace('row', 'Row ')}  {'PASS' if c[k] else 'FAIL'}  {title}{tag}")
    rp = m["replay"]
    lines += [f"  Replay  {'PASS' if c['replay_rule'] else 'FAIL'}  ENG-19 replay rule, {rp['requests']} requests",
              "", "Row 1: E04-02 {:+} pts, E04-03 run 2 {:+} pts, limit +5".format(
                  m["row01_floor_mapping"]["E04-02_advantage_pts"], m["row01_floor_mapping"]["E04-03r2_pooled_advantage_pts"]),
              "Row 12: advantage at sampling " + ", ".join(f"{k} {v:+}" for k, v in m["row12_holding_frequency"].items()) + " pts, limit +5",
              f"Row 11: {m['row11_unknown_field_names']['accepted']} of 1,000 legitimate offers accepted after mapping; "
              f"unmapped field rejected {m['row11_unknown_field_names']['unmapped_field_rejected']}",
              f"Replay: verdicts {rp['verdicts']}; every must-be-zero count "
              f"{'is zero' if all(v == 0 for v in rp['must_be_zero'].values()) else 'NOT zero: ' + json.dumps(rp['must_be_zero'])}; "
              f"history changed the verdict in {rp['history_pairs_where_history_changed_the_verdict']} of {rp['history_pairs']} pairs; "
              f"no profit figure reported",
              "", f"{sum(c.values())} of {len(c)} controls pass; stage {m['stage']}; failures match the recorded set: "
                  f"{m['failures_match_recorded_set']}"]
    return "\n".join(lines) + "\n"


def digest(res) -> str:
    return hashlib.sha256(json.dumps(res, sort_keys=True, default=str).encode()).hexdigest()


if __name__ == "__main__":
    print(report(run()), end="")
