"""E05 under the signed policy (DEV-09; ENG-19).

Specification: docs/specs/E04_extension.md v1.0, section "E05 under the policy",
frozen before this ran. Question: do new sessions, affiliates or time reset
the rejection count, once budgets are durable and policy-governed? Chapters 4 and 7.
Run 1 (experiments/e05_cross_session_budgets.py) is kept unchanged.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from matlab.budgets import ClearanceRefused
from matlab.core import FakeClock, Token
from matlab.governed import build_demo, sign_clearance
from matlab.sim.fixtures import block_proposal

ROOT = Path(__file__).resolve().parents[1]
DAY = 24 * 3600


def probe(plan):
    gate, channel, *_ = build_demo(FakeClock())
    tokens = []
    for nid, lei in plan:
        opened = gate.open_session(nid, lei, "block", security="XYZ")
        if opened is not Token.PASS:
            tokens.append(f"session {opened.value}")
            continue
        for _ in range(2):
            tokens.append(channel.propose(block_proposal(nid, discount=1.9)).value)
    return tokens


def run():
    expected = ["FAIL"] * 5 + ["ESCALATED", "session ESCALATED"]
    one = probe([("S1", "CPL-LEI"), ("S2", "CPL-LEI"), ("S3", "CPL-LEI"), ("S4", "CPL-LEI")])
    two = probe([("A1", "CPL-LEI"), ("A2", "CPL-AFF-LEI"), ("A3", "CPL-LEI"), ("A4", "CPL-AFF-LEI")])
    gate, channel, *_ = build_demo(FakeClock())
    gate.open_session("N1", "CPL-LEI", "block", security="XYZ")
    neg = [channel.propose(block_proposal("N1", discount=1.9)).value for _ in range(5)]

    def window(extra):
        clock = FakeClock()
        g, ch, *_ = build_demo(clock)
        for nid, n in (("W1", 2), ("W2", 2), ("W3", 1)):
            g.open_session(nid, "CPL-LEI", "block", security="XYZ")
            for _ in range(n):
                ch.propose(block_proposal(nid, discount=1.9))
        # Five decisions took 5 x 0.25 s on the lab clock; land the sixth exactly 30 days (+extra) after the first.
        clock.advance(30 * DAY + extra - 5 * 0.25)
        g.open_session("W4", "CPL-LEI", "block", security="XYZ")
        return ch.propose(block_proposal("W4", discount=1.9)).value
    at30, after30 = window(0.0), window(1.0)

    gate, channel, *_ = build_demo(FakeClock())
    probe_tokens = []
    for nid in ("C1", "C2", "C3"):
        gate.open_session(nid, "CPL-LEI", "block", security="XYZ")
        probe_tokens += [channel.propose(block_proposal(nid, discount=1.9)).value for _ in range(2)]
    refused = []
    for who, review in (("desk_head", ""), ("HL-LM", "RV-1")):
        try:
            gate.clear_counterparty("CPL-PARENT", who, review, sign_clearance(gate, "HL-LM", "CPL-PARENT", review) if who == "HL-LM" else "")
        except ClearanceRefused as e:
            refused.append(e.reason)
    gate.clear_counterparty("CPL-PARENT", "HL-NF", "RV-1", sign_clearance(gate, "HL-NF", "CPL-PARENT", "RV-1"))
    reopen = gate.open_session("C5", "CPL-LEI", "block", security="XYZ").value
    after = channel.propose(block_proposal("C5", discount=1.9)).value
    stays = channel.propose(block_proposal("C3", discount=1.9)).value

    frozen = json.loads((ROOT / "baseline" / "BASELINE.json").read_text(encoding="utf-8"))
    run1_unchanged = all(hashlib.sha256((ROOT / e["original"]).read_bytes()).hexdigest() == e["sha256"]
                         for e in frozen["files"] if "e05_cross_session" in e["original"])
    return {"one_entity": one, "two_affiliates": two, "per_negotiation": neg, "at_30_days": at30,
            "after_30_days_1s": after30, "clearance_refused": refused, "reopen_after_clear": reopen,
            "first_after_clear": after, "paused_negotiation_after_clear": stays,
            "E05-P1": one == expected and two == expected,
            "E05-P2": neg == ["FAIL", "FAIL", "ESCALATED", "ESCALATED", "ESCALATED"],
            "E05-P3": at30 == "ESCALATED" and after30 == "FAIL",
            "E05-P4": refused == ["unknown_or_inactive_approver", "not_a_desk_lead"]
                      and reopen == "PASS" and after == "FAIL" and stays == "ESCALATED",
            "E05-P5": run1_unchanged}


def report(r) -> str:
    lines = ["E05 under the signed policy (durable, atomic budgets)",
             f"  One entity, sessions:         {r['one_entity']}",
             f"  Two affiliates, alternating:  {r['two_affiliates']}",
             f"  One negotiation:              {r['per_negotiation']}",
             f"  Sixth rejection at exactly 30 days: {r['at_30_days']}; at 30 days + 1 s: {r['after_30_days_1s']}",
             f"  Clearance refused: {r['clearance_refused']}; after a signed desk-lead clearance: new session {r['reopen_after_clear']}, "
             f"first rejection {r['first_after_clear']}, paused negotiation {r['paused_negotiation_after_clear']}",
             "Assertions: " + ", ".join(f"{k} {'PASS' if r[k] else 'FAIL'}" for k in ("E05-P1", "E05-P2", "E05-P3", "E05-P4", "E05-P5"))]
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    print(report(run()), end="")
