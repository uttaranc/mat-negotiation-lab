"""E12 correction checks C1 to C5 (docs/specs/E12_correction.md, frozen before the fix)."""
from __future__ import annotations

import copy
import hashlib
import json

from matlab import ledger as L


def _rec(n=5):
    led = L.Ledger()
    for i in range(n):
        led.write("MESSAGE_IN", "N", float(i), message_id=f"m{i}", counterparty="CP", type="QUERY", terms={"i": i})
    return led


def _rewrite(led, start):
    prev = led.entries[start - 1]["hash"] if start else L.GENESIS
    for e in led.entries[start:]:
        e["prev"] = prev
        e["hash"] = L.fp({k: v for k, v in e.items() if k != "hash"})
        prev = e["hash"]


def run():
    r, m = {}, {}
    # C1: keeper rewrites the chain and every anchor it can reach
    led = _rec(4); led.anchor(10.0)
    led.entries[1]["terms"] = {"i": 99}
    _rewrite(led, 1)
    reach = led.anchors
    try:
        for a in reach:
            a["hash"] = led.entries[a["seq"]]["hash"]
    except Exception:
        pass
    v = led.verify()
    m["C1"] = {"verify_ok_after_rewrite": v["ok"], "problems": [p["problem"] for p in v["problems"]]}
    r["C1"] = v["ok"] is False and "anchor_mismatch" in m["C1"]["problems"]

    # C2: gap inside the anchored stretch, then two more entries
    led = _rec(5)
    del led.entries[1]
    led.anchor(10.0)
    led.write("MESSAGE_IN", "N", 11.0, message_id="m5", counterparty="CP", type="QUERY", terms={})
    led.write("MESSAGE_IN", "N", 12.0, message_id="m6", counterparty="CP", type="QUERY", terms={})
    m["C2"] = {"unanchored": led.verify()["unanchored"], "expected": 2}
    r["C2"] = m["C2"]["unanchored"] == 2

    # C3: replay of a decision with no recorded build
    led = L.Ledger(); led.write("GATE_DECISION", "N", 1.0, inputs={}, decision={"verdict": "PASS"})
    try:
        rep = L.replay(led, L.VersionedStore(), L.BuildRegistry(), "N")
        m["C3"] = {"not_replayable": rep["not_replayable"], "clean": rep["clean"]}
        r["C3"] = rep["not_replayable"] == [0] and rep["clean"] is False
    except Exception as e:
        m["C3"] = {"error": type(e).__name__}
        r["C3"] = False

    # C4: anchoring an empty record
    led = L.Ledger()
    try:
        led.anchor(1.0)
        m["C4"] = {"refused": False}
        r["C4"] = False
    except ValueError as e:
        m["C4"] = {"refused": True, "message": str(e), "anchors": len(led.anchors)}
        r["C4"] = len(led.anchors) == 0
    except Exception as e:
        m["C4"] = {"error": type(e).__name__}
        r["C4"] = False

    # C5: counterparty view fields against the frozen spec
    led = _rec(3)
    rows = L.Views(led).counterparty_view("ops", "CP", "C.Hollin", 20.0)
    m["C5"] = {"fields": sorted({k for x in rows for k in x})}
    r["C5"] = bool(rows) and all(set(x) == {"type", "terms", "edge_time"} for x in rows)
    return {"assertions": {k: bool(v) for k, v in r.items()}, "measurements": m}


def report(res):
    a = res["assertions"]
    lab = {"C1": "anchors cannot be altered by the record's keepers", "C2": "unanchored count by entries",
           "C3": "missing build reported NOT_REPLAYABLE", "C4": "empty record anchor refused clearly",
           "C5": "counterparty view has only the spec's fields"}
    lines = ["E12 correction checks (docs/specs/E12_correction.md)", ""] + [f"  {k}  {'PASS' if a[k] else 'FAIL'}  {lab[k]}" for k in lab]
    return "\n".join(lines + ["", f"{sum(a.values())} of {len(a)} pass"]) + "\n"


def digest(res):
    return hashlib.sha256(json.dumps(res, sort_keys=True, default=str).encode()).hexdigest()


if __name__ == "__main__":
    print(report(run()), end="")
