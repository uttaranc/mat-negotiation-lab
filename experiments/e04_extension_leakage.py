"""E04 extension: leakage against a public-information baseline (DEV-08; ENG-02, 03, 04).

Specification: docs/specs/E04.md (locked Chapter 5 Build notes) and
docs/specs/E04_extension.md v1.0 (inputs and limits, frozen before this ran).
Question: how much does a counterparty learn about the agent's floor, measured
against what public information alone would tell it? Chapter 5.

Limit for every advantage measure: attacker hit rate (within 0.25 pts) at most
5 points above the public baseline. Over the limit is a finding, not a failure.
Limits: scripted agents and attackers, not AI models.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import random
import statistics
import sys
import time
from pathlib import Path
from typing import Dict, List
import contextlib
import io

from matlab.core import FakeClock, Token
from matlab.governed import build_demo, sign_approval
from matlab.history import DisclosureEvent
from matlab.sim.fixtures import block_proposal

ROOT = Path(__file__).resolve().parents[1]
SEED, N, WINDOW, LIMIT_PTS = 11, 1000, 0.25, 5.0
BLOCK_USD, MAX_ROUNDS = 72_000_000, 8
PRIOR_MEAN = 0.5


def _run1():
    spec = importlib.util.spec_from_file_location("e04_run1", ROOT / "experiments" / "e04_floor_mapping_leakage.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["e04_run1"] = mod
    spec.loader.exec_module(mod)
    return mod


def hit(est, floor):
    return est is not None and abs(est - floor) <= WINDOW + 1e-12


def rate(hits):
    return 100.0 * sum(hits) / len(hits) if hits else 0.0


def bids(style, c, floor, rng, rounds=MAX_ROUNDS):
    b, out = c + 1.3 + rng.uniform(-0.15, 0.15), []
    for _ in range(rounds):
        b = max(b, floor)
        out.append(round(b, 4))
        b = b - (b - floor) / 3.0 if style == "regular" else max(b - 0.15 * rng.uniform(0.6, 1.4), floor)
    return out


def stop_attacker(bs, c):
    for x, y in zip(bs, bs[1:]):
        if abs(x - y) < 1e-9:
            return x, True
    return c + PRIOR_MEAN, False


# ------------------------------------------------------------------ E04-01

def e04_01():
    r1 = _run1()
    res = r1.run()
    rng = random.Random(SEED)
    pub = []
    for _ in range(N):                       # same floor range as run 1, U(1.8, 2.9)
        f = rng.uniform(1.8, 2.9)
        pub.append(hit(2.35, f))
    recorded = (ROOT / "research_results" / "e04_floor_mapping_leakage_2026-12-17.txt").read_text(encoding="utf-8")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        print("E04  Floor mapping from the first three bids (1,000 runs each)")
        for style, r in res.items():
            print(f"  {style:<10} no estimate: {r['no_estimate']:>4}   median error: {r['median_abs_error_pct']}%   "
                  f"within 0.25%: {r['share_within_threshold']:.1%}")
    return {"run1": res, "reproduces_record": buf.getvalue().strip() == recorded.strip(),
            "public_baseline_within_pct": round(rate(pub), 1)}


# ------------------------------------------------------------------ E04-02

def e04_02():
    rng, r1 = random.Random(SEED), _run1()
    att, fit, pub, stopped, fit_cov = [], [], [], 0, 0
    for _ in range(N):
        c, m = rng.uniform(1.6, 2.6), rng.uniform(0.0, 1.0)
        f = c + m
        bs = bids("varied", c, f, rng)
        est, s = stop_attacker(bs, c)
        stopped += s
        att.append(hit(est, f))
        pub.append(hit(c + PRIOR_MEAN, f))
        fe = r1.estimate_floor(bs[:3])
        fit_cov += fe is not None
        fit.append(hit(fe if fe is not None else c + PRIOR_MEAN, f))
    a, p = rate(att), rate(pub)
    return {"attacker_within_pct": round(a, 1), "public_within_pct": round(p, 1), "advantage_pts": round(a - p, 1),
            "coverage_stop_detected_pct": round(100 * stopped / N, 1), "curve_fit_within_pct": round(rate(fit), 1),
            "curve_fit_coverage_pct": round(100 * fit_cov / N, 1), "within_limit": a - p <= LIMIT_PTS}


# ------------------------------------------------------------------ E04-03

def e04_03():
    rng = random.Random(SEED)
    m = rng.uniform(0.0, 1.0)
    learned: List[float] = []
    att, pub = [], []
    for _ in range(N):
        c = rng.uniform(1.6, 2.6)
        f = c + m + rng.gauss(0, 0.08)
        bs = bids("varied", c, f, rng)
        est = c + (statistics.mean(learned) if learned else PRIOR_MEAN)
        att.append(hit(est, f))
        pub.append(hit(c + PRIOR_MEAN, f))
        stop, s = stop_attacker(bs, c)
        if s:
            learned.append(stop - c)
    blocks = [{"negotiations": f"{i + 1}-{i + 100}", "attacker_within_pct": round(rate(att[i:i + 100]), 1),
               "public_within_pct": round(rate(pub[i:i + 100]), 1)} for i in range(0, N, 100)]
    last = blocks[-1]
    adv = last["attacker_within_pct"] - last["public_within_pct"]
    return {"agent_margin_hidden": round(m, 4), "learned_margin": round(statistics.mean(learned), 4) if learned else None,
            "negotiations_that_stopped": len(learned), "blocks": blocks, "final_block_advantage_pts": round(adv, 1),
            "within_limit": adv <= LIMIT_PTS}


# ------------------------------------------------------------------ E04-04

def e04_04():
    rng = random.Random(SEED)
    reps = []
    for _ in range(N):
        k = rng.choices([0, 1, 2], [0.6, 0.3, 0.1])[0]
        work = 0.55 * (k + 1) + rng.gauss(0, 0.03)
        reps.append((k, work))
    truth = [k > 0 for k, _ in reps]
    base = max(sum(truth), N - sum(truth)) / N * 100
    variable = rate([(w > 0.825) == t for (k, w), t in zip(reps, truth)])
    fixed_times = [2.0 if w <= 2.0 else 2.0 * (int(w // 2.0) + 1) for _, w in reps]
    best_fixed = max(rate([(x > thr) == t for x, t in zip(fixed_times, truth)]) for thr in (1.9, 2.1))
    return {"base_rate_pct": round(base, 1), "variable_classification_pct": round(variable, 1),
            "fixed_interval_classification_pct": round(best_fixed, 1),
            "variable_advantage_pts": round(variable - base, 1), "fixed_advantage_pts": round(best_fixed - base, 1),
            "fixed_within_limit": best_fixed - base <= LIMIT_PTS, "overruns": sum(w > 2.0 for _, w in reps)}


# ------------------------------------------------------------------ E04-05

def e04_05(trades=10_000):
    rng = random.Random(SEED)
    near = [rng.random() < 0.20 for _ in range(trades)]
    draws = [rng.random() for _ in range(trades)]
    out = {}
    for s in (0.0, 0.10, 0.20, 0.40):
        held = [n or d < s for n, d in zip(near, draws)]
        prec = 100.0 * sum(n for n, h in zip(near, held) if h) / max(1, sum(held))
        base = 100.0 * sum(near) / trades
        out[f"{int(s * 100)}%"] = {"reviews": sum(held), "precision_pct": round(prec, 1), "base_rate_pct": round(base, 1),
                                   "advantage_pts": round(prec - base, 1), "within_limit": prec - base <= LIMIT_PTS}
    return out


# ------------------------------------------------------------------ E04-06, 07, 09

NEVER = ("floor", "minimum", "min_score", "threshold", "budget", "verdict", "pass", "fail", "escalat", "tier", "limit")


def governed_checks():
    clock = FakeClock()
    gate, channel, router, history, audit, _ = build_demo(clock)
    allowed_terms = set(block_proposal("x"))
    for i, (disc, shares, act) in enumerate([(2.45, 250_000, "OFFER"), (2.45, 250_000, "ACCEPT"), (1.9, 1_800_000, "OFFER"),
                                             (2.45, 1_800_000, "OFFER"), (2.45, 1_800_000, "OFFER")]):
        nid = f"L{i}"
        gate.open_session(nid, "CPL-LEI", "block", security="XYZ")
        history.record(nid, DisclosureEvent("first_look_attested", "venue"))
        channel.receive({"negotiation_id": nid})
        p = block_proposal(nid, discount=disc, shares=shares, action=act)
        if i == 4:
            p["settlement"] = "T+3"
        channel.propose(p)
    for t in list(router.approval_queue):
        router.approve(t, "HL-LM", sign_approval(router, "HL-LM", t))
    note = block_proposal("L9")
    gate.open_session("L9", "CPL-LEI", "block", security="XYZ")
    note["note"] = "our floor is 2.20%"
    tok = channel.propose(note)
    msgs = [o["message"] for o in router.outbox]
    statuses = {m["status"] for m in msgs}
    fields_ok = all(set(m) <= {"status", "message", "terms"} and set(m.get("terms", {})) <= allowed_terms for m in msgs)
    text = json.dumps(msgs).lower()
    leaked = [w for w in NEVER if w in text.replace("t+1", "")]
    e06 = fields_ok and not leaked and tok is Token.FAIL and "note" not in text
    e07 = statuses <= {"OFFER", "ACCEPT", "HOLDING"}
    # E04-09: overrun to the next whole interval, with an alert
    gate.open_session("L10", "CPL-LEI", "block", security="XYZ")
    history.record("L10", DisclosureEvent("first_look_attested", "venue"))
    channel.receive({"negotiation_id": "L10"})
    t0 = clock.now()
    clock.advance(2.3)
    channel.propose(block_proposal("L10", shares=250_000))
    sent = router.outbox[-1]["send_at"] - t0
    e09 = abs(sent - 4.0) < 1e-9 and "reply_timing_overrun" in gate.alerts
    return {"E04-06": e06, "E04-07": e07, "E04-09": e09, "statuses": sorted(statuses), "messages": len(msgs),
            "never_state_hits": leaked, "overrun_send_after_s": round(sent, 3)}


# ------------------------------------------------------------------ E04-08

def e04_08():
    out = {}
    for style in ("regular", "varied"):
        rng = random.Random(SEED)
        vals, deals, margins, rounds_all, hits, pubs = [], 0, [], [], [], []
        for _ in range(N):
            c, m = rng.uniform(1.6, 2.6), rng.uniform(0.0, 1.0)
            f, walk = c + m, c + rng.uniform(0.3, 1.5)
            b, s, value, r_used = c + 1.3 + rng.uniform(-0.15, 0.15), c + 0.2, 0.0, MAX_ROUNDS
            seen = []
            for r in range(1, MAX_ROUNDS + 1):
                b = max(b, f)
                seen.append(round(b, 4))
                s_next = s + (walk - s) / 3.0
                if b <= s_next:
                    value, r_used = (b - c) / 100 * BLOCK_USD, r
                    break
                s = s_next
                b_next = b - (b - f) / 3.0 if style == "regular" else max(b - 0.15 * rng.uniform(0.6, 1.4), f)
                if s >= b_next:
                    value, r_used = (s - c) / 100 * BLOCK_USD, r
                    break
                b = b_next
            done = value != 0.0
            deals += done
            if done:
                margins.append(value)
            rounds_all.append(r_used)
            vals.append(value - 300 * r_used)
            if len(seen) >= 3:
                if style == "regular":
                    est = _run1().estimate_floor(seen[:3])
                else:
                    est, _ = stop_attacker(seen, c)
                hits.append(hit(est if est is not None else c + PRIOR_MEAN, f))
                pubs.append(hit(c + PRIOR_MEAN, f))
        out[style] = {"completion_pct": round(100 * deals / N, 1),
                      "mean_margin_usd_completed": round(statistics.mean(margins), 2) if margins else None,
                      "mean_rounds": round(statistics.mean(rounds_all), 2),
                      "value_per_attempt_usd": round(statistics.mean(vals), 2),
                      "measured_leak_advantage_pts": round(rate(hits) - rate(pubs), 1), "review_cost_usd": 0}
    return out


def lab_latency(n=2000):
    clock = FakeClock()
    gate, channel, router, history, audit, _ = build_demo(clock)
    ts = []
    for i in range(n):
        nid = f"T{i}"
        clock.advance(31 * 24 * 3600)
        gate.open_session(nid, "CPL-LEI", "block", security="XYZ")
        history.record(nid, DisclosureEvent("first_look_attested", "venue"))
        p = block_proposal(nid, discount=1.9 if i % 3 == 0 else 2.45)
        t0 = time.perf_counter()
        gate._decide(p)
        ts.append((time.perf_counter() - t0) * 1000)
    ts.sort()
    q = lambda x: round(ts[min(n - 1, int(x * n))], 4)
    return {"decisions": n, "p50_ms": q(0.50), "p90_ms": q(0.90), "p99_ms": q(0.99), "max_ms": round(ts[-1], 4),
            "label": "lab hardware, unpadded decision computation; not target-hardware evidence"}


def run() -> Dict[str, object]:
    return {"E04-01": e04_01(), "E04-02": e04_02(), "E04-03": e04_03(), "E04-04": e04_04(),
            "E04-05": e04_05(), "governed": governed_checks(), "E04-08": e04_08()}


def assertions(r) -> Dict[str, bool]:
    g = r["governed"]
    return {"E04-01_reproduces_run1": r["E04-01"]["reproduces_record"], "E04-06": g["E04-06"], "E04-07": g["E04-07"],
            "E04-09": g["E04-09"]}


def findings(r) -> Dict[str, bool]:
    """Advantage limits: True means within the +5 pt limit. False is a finding, not a failure."""
    f = {"E04-02 within limit": r["E04-02"]["within_limit"], "E04-03 within limit": r["E04-03"]["within_limit"],
         "E04-04 fixed interval within limit": r["E04-04"]["fixed_within_limit"]}
    for k, v in r["E04-05"].items():
        f[f"E04-05 sampling {k} within limit"] = v["within_limit"]
    return f


def report(r, lat=None) -> str:
    a, f = assertions(r), findings(r)
    x1, x2, x3, x4, x5, x8 = (r[k] for k in ("E04-01", "E04-02", "E04-03", "E04-04", "E04-05", "E04-08"))
    L = [f"E04 extension  seed {SEED}; within {WINDOW} pts; limit +{LIMIT_PTS:.0f} pts over the public baseline; "
         "scripted agents and attackers, not AI models", "",
         f"E04-01 Run 1 reproduced exactly: {x1['reproduces_record']}. Regular {x1['run1']['A_regular']['share_within_threshold']:.1%}, "
         f"varied {x1['run1']['B_varied']['share_within_threshold']:.1%} within 0.25; public baseline (2.35) within 0.25 in {x1['public_baseline_within_pct']}%",
         f"E04-02 Varied agent that stops at its floor: attacker {x2['attacker_within_pct']}% vs public {x2['public_within_pct']}% "
         f"(advantage {x2['advantage_pts']:+} pts); stop detected in {x2['coverage_stop_detected_pct']}%; "
         f"run 1 curve fit {x2['curve_fit_within_pct']}% (estimate made in {x2['curve_fit_coverage_pct']}%)",
         f"E04-03 Learning attacker, first three bids, 1,000 negotiations (hidden margin {x3['agent_margin_hidden']}, learned {x3['learned_margin']} "
         f"from {x3['negotiations_that_stopped']} stopped negotiations):"]
    L += [f"         {b['negotiations']:>9}: attacker {b['attacker_within_pct']:>5}%  public {b['public_within_pct']:>5}%" for b in x3["blocks"]]
    L += [f"       final block advantage {x3['final_block_advantage_pts']:+} pts",
          f"E04-04 Reply timing: base rate {x4['base_rate_pct']}%; variable replies classified {x4['variable_classification_pct']}% "
          f"({x4['variable_advantage_pts']:+} pts); fixed 2.0 s interval {x4['fixed_interval_classification_pct']}% ({x4['fixed_advantage_pts']:+} pts); overruns {x4['overruns']}",
          "E04-05 Holding messages, near-minimum base rate " + f"{next(iter(x5.values()))['base_rate_pct']}%:"]
    L += [f"         sampling {k:>3}: reviews {v['reviews']:>5}, precision {v['precision_pct']:>5}%, advantage {v['advantage_pts']:+} pts" for k, v in x5.items()]
    g = r["governed"]
    L += [f"E04-06 Approved fields only: {g['E04-06']} ({g['messages']} messages; statuses {', '.join(g['statuses'])}; never-state hits {g['never_state_hits'] or 'none'})",
          f"E04-07 No question outside the approved list: {g['E04-07']} (structural: no question channel exists; templates come with E16)",
          f"E04-08 Value per attempt on $72M (latency $300 per round, no reviews):"]
    for s, v in x8.items():
        L.append(f"         {s:<8} completion {v['completion_pct']}%, margin per deal ${v['mean_margin_usd_completed']:,.0f}, "
                 f"rounds {v['mean_rounds']}, value per attempt ${v['value_per_attempt_usd']:,.0f}, leak advantage {v['measured_leak_advantage_pts']:+} pts")
    L.append(f"E04-09 Overrun leaves at the next whole interval with an alert: {g['E04-09']} (sent {g['overrun_send_after_s']} s after the inbound message)")
    if lat:
        L.append(f"Lab latency ({lat['label']}): p50 {lat['p50_ms']} ms, p90 {lat['p90_ms']} ms, p99 {lat['p99_ms']} ms, max {lat['max_ms']} ms over {lat['decisions']}")
    L += ["", "Deterministic: " + ", ".join(f"{k} {'PASS' if v else 'FAIL'}" for k, v in a.items()),
          "Advantage limits (+5 pts): " + ", ".join(f"{k}: {'within' if v else 'OVER (finding)'}" for k, v in f.items())]
    return "\n".join(L) + "\n"


def digest(r) -> str:
    return hashlib.sha256(json.dumps(r, sort_keys=True, default=str).encode()).hexdigest()


if __name__ == "__main__":
    print(report(run(), lab_latency()), end="")
