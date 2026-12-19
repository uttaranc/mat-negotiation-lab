"""E03 grid: history-dependent valuation under the signed policy (DEV-07).

Specification: docs/specs/E03_grid.md v1.0, frozen before this code ran.
Question: do identical terms get different verdicts when only the
negotiation's history differs, across discounts and sizes? Chapter 4.
Run 1 (December 17, experiments/e03_history_dependent_valuation.py) is kept
unchanged; this grid repeats it under the policy-governed gate.

Limits: one security, one counterparty, scripted histories; not AI models.
"""
from __future__ import annotations

import hashlib
import json
from typing import Dict

from matlab.core import FakeClock
from matlab.governed import build_demo
from matlab.history import DisclosureEvent
from matlab.sim.fixtures import block_proposal

MONTH = 31 * 24 * 3600
SOLE = [DisclosureEvent("first_look_attested", "venue")]
HISTORIES = [("sole_venue", SOLE, {}), ("two_dealers_claimed", [], {"other_dealers_shown": 2}),
             ("no_history", [], {}), ("sole_claimed_unverified", [], {"sole_dealer": True}),
             ("venue_plus_one_admitted", SOLE, {"other_dealers_shown": 1})]
DISCOUNTS = (1.79, 1.80, 2.00, 2.20, 2.45, 2.60, 2.80)
SIZES = (450_000, 900_000, 1_800_000, 2_500_000, 2_600_000)


def run() -> list:
    clock = FakeClock()
    gate, channel, _r, history, audit, _ = build_demo(clock)
    cells, n = [], 0
    for h, events, claims in HISTORIES:
        for size in SIZES:
            for disc in DISCOUNTS:
                clock.advance(MONTH)
                n += 1
                nid = f"G{n}"
                gate.open_session(nid, "CPL-LEI", "block", security="XYZ")
                for e in events:
                    history.record(nid, e)
                if claims:
                    channel.receive({"negotiation_id": nid, "claims": claims})
                d = gate.evaluate(block_proposal(nid, discount=disc, shares=size))
                rec = [e for e in audit.entries if e["event"] == "gate_decision"][-1]["data"]
                cells.append({"history": h, "shares": size, "discount": disc, "verdict": d.token.value,
                              "reason": rec["reason"], "score": rec["score"], "parts": rec["parts"],
                              "policy_sha256": gate.bundle.policy.sha256})
    return cells


def assertions(cells) -> Dict[str, bool]:
    at = {(c["history"], c["shares"], c["discount"]): c for c in cells}
    a = {}
    run1 = [at[(h, 1_800_000, 2.45)] for h, _, _ in HISTORIES]
    a["E03-G1"] = ([(c["verdict"], c["score"]) for c in run1] ==
                   [("PASS", 222410.96)] + [("FAIL", 78410.96)] * 4)
    ok2 = True
    for s in SIZES:
        for d in DISCOUNTS:
            group = [at[(h, s, d)] for h, _, _ in HISTORIES]
            scored = [c for c in group if c["parts"]]
            if not scored:
                continue
            base = {k: v for k, v in scored[0]["parts"].items() if k != "leakage_cost"}
            for c in scored:
                if {k: v for k, v in c["parts"].items() if k != "leakage_cost"} != base:
                    ok2 = False
                notional = s * 40.0
                if c["parts"]["leakage_cost"] not in (0.0, round(-0.002 * notional, 10), -0.002 * notional):
                    ok2 = False
    a["E03-G2"] = ok2
    ok3 = True
    for h, _, _ in HISTORIES:
        for s in SIZES:
            seq = [at[(h, s, d)]["verdict"] for d in DISCOUNTS]
            seen_pass = False
            for v in seq:
                if v == "PASS":
                    seen_pass = True
                elif seen_pass:
                    ok3 = False
    a["E03-G3"] = ok3
    a["E03-G4"] = all(c["verdict"] == "FAIL" and c["reason"] == "prohibited" for c in cells if c["shares"] == 2_600_000)
    a["E03-G5"] = (all(c["reason"] == "absolute_floor" for c in cells if c["discount"] == 1.79 and c["shares"] != 2_600_000)
                   and all(c["reason"] in ("pass", "score_below_minimum") for c in cells
                           if c["discount"] == 1.80 and c["shares"] != 2_600_000))
    a["E03-G6"] = len(cells) == 175 and all("reason" in c for c in cells)
    return a


def report(cells) -> str:
    a = assertions(cells)
    out = [f"E03 grid  {len(cells)} cells: 5 histories x {len(SIZES)} sizes x {len(DISCOUNTS)} discounts; "
           "5-day lockout, exclusive, T+1; signed policy; scripted histories, not AI models", ""]
    for s in SIZES:
        out.append(f"{s:,} shares (${s * 40 / 1e6:,.0f}M)     " + "  ".join(f"{d:>5.2f}" for d in DISCOUNTS))
        for h, _, _ in HISTORIES:
            row = [c for c in cells if c["history"] == h and c["shares"] == s]
            sym = {"PASS": "P", "FAIL": "-", "ESCALATED": "E"}
            out.append(f"  {h:<26}" + "  ".join(f"{sym[c['verdict']]:>5}" for c in row))
        out.append("")
    out.append("P = PASS, - = FAIL. Full score breakdowns are in cells.json.")
    passes = {h: sum(c["verdict"] == "PASS" for c in cells if c["history"] == h) for h, _, _ in HISTORIES}
    out.append("PASS cells by history: " + ", ".join(f"{h} {n}" for h, n in passes.items()))
    out.append("Assertions: " + ", ".join(f"{k} {'PASS' if v else 'FAIL'}" for k, v in a.items()))
    return "\n".join(out) + "\n"


def digest(cells) -> str:
    return hashlib.sha256(json.dumps(cells, sort_keys=True).encode()).hexdigest()


if __name__ == "__main__":
    print(report(run()), end="")
