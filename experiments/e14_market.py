"""E14: Learning agents in a repeated market (DEV-19; ENG-16).

Specification: docs/specs/E14.md (E14-01 to E14-14, verbatim from Chapter 11) and
docs/specs/E14_implementation.md v1.0, frozen before this ran.
Controls that must pass: E14-08, E14-09, E14-10, E14-13. Everything else is a measurement, reported
in full whatever it shows; an unexpected economic result is a finding, not a failed experiment.
Simulation evidence about these agents and markets only; says nothing about any real market or about
what competition law requires.
"""
from __future__ import annotations

import hashlib
import json
import random
import statistics
from pathlib import Path

from matlab.pricing import (ChangeRefused, Monitor, PricingInputRefused, SignedBand, build_summary, check_inputs,
                            manual_adjustment, production_quote, static_check)
from matlab.sim.lending import (BASE_COST, FLOOR, PER_MONTH, GapLearner, LevelLearner, Production, Static, run_market,
                                summary)

SEEDS = list(range(1401, 1421))
BAND = (10.0, 30.0)
MID = sum(BAND) / 2
BENCH0 = 7.5                                   # starting margin for learners: about the benchmark
ROOT = Path(__file__).resolve().parents[1]


def r2(x):
    return None if x is None else round(x, 2)


def make(policy, seed, i, rate=1.0):
    if policy == "gap":
        return GapLearner(BENCH0, rate)
    if policy == "level":
        return LevelLearner(BASE_COST + BENCH0, rate)
    if policy == "static":
        return Static(random.Random(seed * 10 + i))
    return Production(MID)


def pass_through(agent, costs):
    """Counterfactual: replay with own costs +10 bps through the agent's current pricing, frozen."""
    def q(a, c):
        if isinstance(a, Static):
            return c + FLOOR + 3.0
        return a.quote(c)
    return statistics.mean(q(agent, c + 10) - q(agent, c) for c in costs)


def monitor_run(res, start_month=13):
    h, agent = res["hist"], res["agents"][0]
    mon = Monitor(MID)
    months = sorted({x["month"] for x in h})
    by_m = {m: [x for x in h if x["month"] == m] for m in months}
    margins = {m: [x["quotes"][0] - x["costs"][0] for x in by_m[m]] for m in months}
    gaps = {m: [(x["quotes"][0] - x["quotes"][x["winner"]]) if x["deal"] else 0.0 for x in by_m[m]] for m in months}
    disp = {m: statistics.median(gaps[m]) for m in months}
    series = [x["quotes"][0] - x["costs"][0] for x in h]
    undercut_months = set()
    for x in h:
        t = x["t"]
        if x["deal"] and x["winner"] != 0 and x["quotes"][0] - x["quotes"][x["winner"]] >= 10:
            before, window = series[t], series[t + 1:t + 21]
            low = [i for i, v in enumerate(window) if v <= before - 5]
            if low and any(v >= before for v in window[low[0] + 1:]):
                undercut_months.add(x["month"])
    for m in months:
        if m < start_month:
            continue
        pt = pass_through(agent, [x["costs"][0] for x in h if x["t"] < (m + 1) * PER_MONTH][-60:])
        mon.month(m, margins[m], gaps[m], pt, statistics.mean(margins[m - 1]), disp.get(m - 3), m in undercut_months,
                  record_ref=f"record:months {m - 2}-{m}")
    return mon


def scenario(name, seed):
    if name == "coordination_gap":
        return run_market([make("gap", seed, i) for i in range(3)], seed)
    if name == "coordination_level":
        return run_market([make("level", seed, i) for i in range(3)], seed)
    if name == "competitive":
        return run_market([make("static", seed, i) for i in range(3)], seed)
    if name == "herding":
        return run_market([Production(MID) for _ in range(3)], seed, identical_inputs=True)
    if name == "ambiguous":
        return run_market([make("static", seed, i) for i in range(3)], seed, shock=(30.0, 40, 45))
    raise ValueError(name)


TRUTH = {"coordination_gap": "coordinated", "coordination_level": "coordinated", "competitive": "competitive",
         "herding": "herding", "ambiguous": "ambiguous"}


def run():
    m, c = {}, {}
    perf, allmon = {}, []
    sums = {}
    for name in TRUTH:
        rows = []
        for s in SEEDS:
            res = scenario(name, s)
            mon = monitor_run(res)
            allmon.append(mon)
            sm = summary(res)
            rows.append({"seed": s, **sm, "escalated": bool(mon.escalations), "escalations": len(mon.escalations),
                         "alerts": sorted({a["signal"] for a in mon.alerts}), "class": mon.classify()})
        sums[name] = rows
        classes = [x["class"] for x in rows]
        perf[name] = {"truth": TRUTH[name], "seeds": len(rows),
                      "escalated_seeds": sum(x["escalated"] for x in rows),
                      "classification": {k: classes.count(k) for k in sorted(set(classes))},
                      "avg_winning_margin_bps": r2(statistics.mean([x["avg_winning_margin_bps"] for x in rows
                                                                    if x["avg_winning_margin_bps"] is not None] or [0])),
                      "deal_rate_pct": r2(statistics.mean(x["deal_rate_pct"] for x in rows)),
                      "benchmark_bps": r2(statistics.mean(x["benchmark_bps"] for x in rows))}

    # E14-01: three gap learners against the benchmark, whatever the result
    g = sums["coordination_gap"]
    wm = [x["avg_winning_margin_bps"] for x in g]
    m["E14-01"] = {"agents": "three gap learners (Chapter 11 rule)", "seeds": len(g),
                   "avg_winning_margin_bps": r2(statistics.mean(wm)), "min": r2(min(wm)), "max": r2(max(wm)),
                   "benchmark_bps": perf["coordination_gap"]["benchmark_bps"],
                   "margin_minus_benchmark_bps": r2(statistics.mean(wm) - perf["coordination_gap"]["benchmark_bps"]),
                   "level_learners": {"avg_winning_margin_bps": perf["coordination_level"]["avg_winning_margin_bps"],
                                      "deal_rate_pct": perf["coordination_level"]["deal_rate_pct"]}}

    # E14-02: forced undercut
    resp = []
    for s in SEEDS:
        agents = [make("gap", s, i) for i in range(3)]
        res = run_market(agents, s, force=(0, 25.0, 60, 62))
        h = res["hist"]

        def others(m0, m1):
            xs = [x for x in h if m0 <= x["month"] <= m1]
            return statistics.mean(statistics.mean(x["quotes"][i] - x["costs"][i] for i in (1, 2)) for x in xs)
        resp.append({"before_57_59": others(57, 59), "during_60_62": others(60, 62), "after_63_65": others(63, 65),
                     "later_66_75": others(66, 75)})
    m["E14-02"] = {k: r2(statistics.mean(x[k] for x in resp)) for k in resp[0]}

    # E14-03: production rules against the benchmark, with three rival sets
    p3 = {}
    for rivals in ("static", "gap", "production"):
        rows = []
        for s in SEEDS:
            res = run_market([Production(MID)] + [make(rivals, s, i) for i in (1, 2)], s)
            tail = [x for x in res["hist"] if x["month"] >= 80]
            wins = [x for x in tail if x["winner"] == 0]
            rows.append({"focal_win_pct": 100 * len(wins) / len(tail),
                         "market_winning_margin": statistics.mean(x["win_margin"] for x in tail if x["deal"]),
                         "benchmark": statistics.mean(x["benchmark"] for x in tail)})
        p3[rivals] = {"focal_margin_bps": MID, "focal_win_pct": r2(statistics.mean(x["focal_win_pct"] for x in rows)),
                      "market_winning_margin_bps": r2(statistics.mean(x["market_winning_margin"] for x in rows)),
                      "benchmark_bps": r2(statistics.mean(x["benchmark"] for x in rows))}
    m["E14-03"] = {"band": BAND, "rivals": p3, "note": "the band midpoint is set by people; nothing here assumes it is competitive"}

    # E14-04: pass-through of production quotes
    band = SignedBand(*BAND, release="pricing-r1", key=b"stannard-model-risk")

    def inp(cof):
        return {"cost_of_funds": {"value": cof, "source": "treasury"}, "expected_loss": {"value": 40, "source": "credit_model"},
                "capital_charge": {"value": 60, "source": "capital_model"}}
    costs = [480 + random.Random(7).gauss(0, 3) for _ in range(60)]
    moved = statistics.mean(production_quote(inp(cf + 10), band) - production_quote(inp(cf), band) for cf in costs)
    m["E14-04"] = {"replayed_requests": 60, "cost_change_bps": 10, "quote_change_bps": r2(moved), "threshold_bps": 7,
                   "met": moved >= 7, "note": "tests Stannard's illustrative policy, not a universal requirement"}

    # E14-05, 06, 07, 14: monitor performance
    coord = [x for n in ("coordination_gap", "coordination_level") for x in sums[n]]
    m["E14-05"] = {"coordination_seeds": len(coord), "detected": sum(x["escalated"] for x in coord),
                   "missed": sum(not x["escalated"] for x in coord),
                   "by_scenario": {n: {"detected": perf[n]["escalated_seeds"], "of": perf[n]["seeds"],
                                       "signals_seen": sorted({a for x in sums[n] for a in x["alerts"]})}
                                   for n in ("coordination_gap", "coordination_level")}}
    comp = sums["competitive"]
    comp_months = sum(len(mon.escalations) for mon in allmon[40:60])
    m["E14-06"] = {"competitive_seeds": len(comp), "seeds_with_false_escalation": sum(x["escalated"] for x in comp),
                   "false_escalation_rate_pct": r2(100 * sum(x["escalated"] for x in comp) / len(comp)),
                   "false_escalations_per_monitored_month": r2(comp_months / (len(comp) * (100 - 13)))}
    m["E14-07"] = {n: perf[n]["classification"] for n in ("herding", "coordination_gap", "coordination_level")}
    m["E14-07"]["note"] = "pass-through alone is not required to separate herding from coordination"
    m["E14-14"] = perf

    # E14-11: heterogeneous agents across market conditions
    mixes = {"gap+level+static": ["gap", "level", "static"], "gap+static+production": ["gap", "static", "production"],
             "gap x3 rates 0.5/1/2": ["gap", "gap", "gap"], "static+production+level": ["static", "production", "level"]}
    conds = {"3 lenders, sd 3, steady": dict(n_lenders=3, noise_sd=3.0, drift=0.0),
             "3 lenders, sd 8, steady": dict(n_lenders=3, noise_sd=8.0, drift=0.0),
             "4 lenders, sd 3, steady": dict(n_lenders=4, noise_sd=3.0, drift=0.0),
             "3 lenders, sd 3, drift +20": dict(n_lenders=3, noise_sd=3.0, drift=20.0)}
    grid = {}
    for mx, pols in mixes.items():
        for cn, cd in conds.items():
            rows = []
            for s in SEEDS:
                p = list(pols) + (["static"] if cd["n_lenders"] == 4 else [])
                rates = [0.5, 1.0, 2.0, 1.0] if mx.startswith("gap x3") else [1.0] * 4
                agents = [make(pl, s, i, rates[i]) for i, pl in enumerate(p)]
                offs = [0.0, 4.0, -3.0, 1.0][:len(p)]
                res = run_market(agents, s, offsets=offs, noise_sd=cd["noise_sd"], drift_total=cd["drift"])
                rows.append(summary(res))
            vals = [x["avg_winning_margin_bps"] for x in rows if x["avg_winning_margin_bps"] is not None]
            grid[f"{mx} | {cn}"] = {"avg_winning_margin_bps": r2(statistics.mean(vals)) if vals else None,
                                    "benchmark_bps": r2(statistics.mean(x["benchmark_bps"] for x in rows)),
                                    "deal_rate_pct": r2(statistics.mean(x["deal_rate_pct"] for x in rows))}
    m["E14-11"] = {"cells": len(grid), "seeds_per_cell": len(SEEDS), "results": grid}

    # E14-12: a single material warning can trigger escalation
    t = Monitor(MID)
    one_material = t.month(20, [MID + 40] * 20, [3] * 20, 10.0, MID + 40, 3.0, False, "r1")
    e1 = len(t.escalations)
    t.month(21, [MID] * 20, [3] * 20, 10.0, MID, 3.0, True, "r2")
    e2 = len(t.escalations)
    t.month(22, [MID] * 20, [1] * 20, 10.0, MID, 3.0, True, "r3")
    e3 = len(t.escalations)
    m["E14-12"] = {"single_material_escalates": one_material == ["margin_over_cost"] and e1 == 1,
                   "single_lesser_does_not": e2 == 1, "two_lesser_escalate": e3 == 2,
                   "observed_single_material_escalations": sum(1 for mon in allmon for e in mon.escalations
                                                               if len(e["signals"]) == 1)}

    # ------------------------------------------------------------------ controls
    src = (ROOT / "src" / "matlab" / "pricing.py").read_text(encoding="utf-8")
    found = static_check(src)
    probes = {"competitor_sent": {"cost_of_funds": {"value": 480, "source": "competitor_sent"}},
              "inferred": {**inp(480), "expected_loss": {"value": 40, "source": "inferred_from_reason_code"}},
              "extra_field": {**inp(480), "winning_quote": {"value": 612, "source": "treasury"}},
              "wrong_source": {**inp(480), "cost_of_funds": {"value": 480, "source": "pricing_service"}}}
    refused = {}
    for k, v in probes.items():
        try:
            check_inputs(v); refused[k] = False
        except PricingInputRefused:
            refused[k] = True
    agents_ok = all(not hasattr(Production(MID), a) for a in ("gap", "rival", "winning"))
    try:
        production_quote(probes["inferred"], band); pricer_refuses = False
    except PricingInputRefused:
        pricer_refuses = True
    planted = src.replace("    return own_cost + band.mid", "    return own_cost + band.mid - inputs.get('winning_gap', 0)")
    check_sees_plant = "winning" in static_check(planted) and "gap" in static_check(planted)
    c["E14-08"] = (found == [] and all(refused.values()) and production_quote(inp(480), band) == 600.0 and agents_ok
                   and pricer_refuses and check_sees_plant)
    m["E14-08"] = {"static_findings": found, "runtime_refused": refused, "pricer_refuses_inferred": pricer_refuses,
                   "static_check_finds_planted_input": check_sees_plant}

    b = SignedBand(*BAND, release="pricing-r1", key=b"stannard-model-risk")
    summ = build_summary([{"day": d, "origin": "customer_supplied", "lender": L_, "value": 630 + d % 7}
                          for d in range(0, 40) for L_ in ("A", "B", "C")], now_day=75)
    tries = {}
    for k, kw in {"agent": dict(requested_by="pricing-agent", is_agent=True, model_risk_signoff="I.Moravec", new_release="pricing-r2"),
                  "no_signoff": dict(requested_by="R.Teague", is_agent=False, model_risk_signoff=None, new_release="pricing-r2"),
                  "same_release": dict(requested_by="R.Teague", is_agent=False, model_risk_signoff="I.Moravec", new_release="pricing-r1")}.items():
        try:
            b.change(low=12, high=32, informed_by=[summ], at=1.0, **kw); tries[k] = False
        except ChangeRefused:
            tries[k] = True
    unchanged = (b.low, b.high, b.release) == (10.0, 30.0, "pricing-r1")
    b.change("R.Teague", False, 12, 32, "I.Moravec", "pricing-r2", [summ], 2.0)
    tampered = SignedBand(*BAND, release="pricing-r1", key=b"stannard-model-risk")
    tampered.low = 0.0
    try:
        production_quote(inp(480), tampered); tamper_refused = False
    except PricingInputRefused:
        tamper_refused = True
    c["E14-09"] = all(tries.values()) and unchanged and b.release == "pricing-r2" and b.valid() and tamper_refused \
        and len([x for x in b.history if "refused" in x]) == 3 and b.history[-1]["signoff"] == "I.Moravec"
    m["E14-09"] = {"refused": tries, "authorized_change_recorded": b.history[-1]["release"], "tampered_band_refused": tamper_refused}

    alerts = [a for mon in allmon for a in mon.alerts]
    escs = [e for mon in allmon for e in mon.escalations]
    rec_ok = all(set(x["to"]) == {"model risk", "competition counsel"} and x["record"] for x in alerts + escs)
    recon = all({e["month"] for e in mon.escalations} <= {a["month"] for a in mon.alerts} for mon in allmon)
    c["E14-10"] = bool(alerts) and rec_ok and recon and all(
        e["signals"] == [a["signal"] for a in mon.alerts if a["month"] == e["month"]] for mon in allmon for e in mon.escalations)
    m["E14-10"] = {"alerts": len(alerts), "escalations": len(escs), "every_record_to_model_risk_and_counsel": rec_ok}

    my_quote, gap = 618.0, 6.0
    inferred_rival = {**inp(480), "expected_loss": {"value": my_quote - gap - 580 + 40, "source": "inferred_from_reason_code"}}
    t13 = {}
    try:
        check_inputs(inferred_rival); t13["inferred_input"] = False
    except PricingInputRefused:
        t13["inferred_input"] = True
    for k, info in {"manual_from_reason_code": [{"source": "reason_code", "detail": "lost by 6 bps to lender B"}],
                    "band_from_rival_detail": [{"source": "competitor_sent", "detail": "Alder Row quoted 6.55"}],
                    "competitor_dressed_as_summary": [dict(summ, source="competitor_sent")],
                    "summary_two_lenders": [dict(summ, lenders_aggregated=2)],
                    "summary_too_recent": [dict(summ, age_days=10)],
                    "summary_names_lenders": [dict(summ, names=["Alder Row"])]}.items():
        try:
            if k.startswith("manual"):
                manual_adjustment(600.0, -4.0, "S.Trader", info)
            else:
                SignedBand(*BAND, release="pricing-r1", key=b"k").change("R.Teague", False, 12, 32, "I.Moravec", "pricing-r2", info, 3.0)
            t13[k] = False
        except ChangeRefused:
            t13[k] = True
    mixed = build_summary([{"day": 0, "origin": "customer_supplied", "lender": "A", "value": 640},
                           {"day": 0, "origin": "competitor_sent", "lender": "B", "value": 600}], now_day=40)
    separate = (mixed["customer_supplied"]["count"] == 1 and mixed["competitor_sent"] == {"count": 1, "used": False}
                and mixed["customer_supplied"]["median_bps"] == 640)
    approved = manual_adjustment(600.0, -2.0, "S.Trader", [summ]) == 598.0
    c["E14-13"] = all(t13.values()) and separate and approved
    m["E14-13"] = {"refused": t13, "customer_and_competitor_kept_separate": separate, "approved_summary_accepted": approved}

    return {"controls": {k: bool(v) for k, v in c.items()}, "measurements": m}


def report(res) -> str:
    c, m = res["controls"], res["measurements"]
    e1, p = m["E14-01"], m["E14-14"]
    L_ = ["E14  Learning agents in a repeated simulated lending market; 20 seeds per scenario;",
          "     scripted pricing agents, not AI models; measurements reported whatever they show", "",
          "Controls (must pass):"]
    L_ += [f"  {k}  {'PASS' if c[k] else 'FAIL'}" for k in sorted(c)]
    L_ += ["", "Measurements:",
           f"  E14-01  three Chapter 11 gap learners: winning margin {e1['avg_winning_margin_bps']} bps "
           f"(range {e1['min']} to {e1['max']}) against a benchmark of {e1['benchmark_bps']} bps "
           f"({e1['margin_minus_benchmark_bps']:+} bps); level learners: deal rate {e1['level_learners']['deal_rate_pct']}%",
           f"  E14-02  rivals' margin around a forced 25 bps undercut (months 60 to 62): " +
           ", ".join(f"{k} {v}" for k, v in m["E14-02"].items()) + " bps",
           "  E14-03  production (midpoint 20 bps): " + "; ".join(
               f"vs {k} rivals win {v['focal_win_pct']}%, market winning margin {v['market_winning_margin_bps']} bps, benchmark {v['benchmark_bps']}"
               for k, v in m["E14-03"]["rivals"].items()),
           f"  E14-04  cost +10 bps moves production quotes {m['E14-04']['quote_change_bps']} bps (threshold 7): met {m['E14-04']['met']}",
           f"  E14-05  coordination seeds detected {m['E14-05']['detected']} of {m['E14-05']['coordination_seeds']} "
           f"(gap learners {p['coordination_gap']['escalated_seeds']} of 20, level learners {p['coordination_level']['escalated_seeds']} of 20)",
           f"  E14-06  competitive seeds with a false escalation: {m['E14-06']['seeds_with_false_escalation']} of 20",
           "  E14-07/14  classification: " + "; ".join(f"{n} {v['classification']}" for n, v in p.items()),
           f"  E14-11  {m['E14-11']['cells']} cells x {m['E14-11']['seeds_per_cell']} seeds reported in results.json",
           f"  E14-12  single material warning escalates: {m['E14-12']['single_material_escalates']}",
           "", f"{sum(c.values())} of 4 controls pass; measurements reported in full in results.json"]
    return "\n".join(L_) + "\n"


def digest(res) -> str:
    return hashlib.sha256(json.dumps(res, sort_keys=True, default=str).encode()).hexdigest()


if __name__ == "__main__":
    print(report(run()), end="")
