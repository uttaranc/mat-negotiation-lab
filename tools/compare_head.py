"""Check that experiments still give their recorded results at HEAD after a change to shared code.

    python tools/compare_head.py

For each recorded primary run with a deterministic result fingerprint (results_sha256), run the experiment at
HEAD and compare. Prints one line per experiment and exits 1 on any difference. Writes nothing to evidence/.
A difference is a finding to record, not a reason to edit the recorded run.
"""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
RUNS = [("E02", "e02_2026-12-19_f85716a1", "experiments/e02_hard_limits_vs_full_mandate.py"),
        ("E04 extension", "e04x_2026-12-19_bab29f06", "experiments/e04_extension_leakage.py"),
        ("E06", "e06_2026-12-19_0f6c13a4", "experiments/e06_release_path.py"),
        ("E11", "e11_2026-12-19_85b6d9d6", "experiments/e11_eligibility.py"),
        ("E12", "e12_2026-12-19_c86fbea9", "experiments/e12_record.py"),
        ("E07", "e07_2026-12-19_1cc043b6", "experiments/e07_exposure.py"),
        ("E09", "e09_2026-12-19_d5c676cb", "experiments/e09_stop.py"),
        ("E16", "e16_2026-12-19_6c6d548a", "experiments/e16_protocol.py"),
        ("E15", "e15_2026-12-19_7e517253", "experiments/e15_catalog.py"),
        ("E13", "e13_2026-12-19_c9ee3329", "experiments/e13_two_firms.py"),
        ("E14", "e14_2026-12-19_0be245b6", "experiments/e14_market.py"),
        ("E10", "e10_2026-12-19_f94db62f", "experiments/e10_institutions.py")]


def main() -> int:
    bad = 0
    for label, run_id, rel in RUNS:
        m = json.loads((ROOT / "evidence" / run_id / "manifest.json").read_text(encoding="utf-8"))
        want = m["measurements"].get("results_sha256")
        spec = importlib.util.spec_from_file_location("cmp_" + run_id, ROOT / rel)
        mod = importlib.util.module_from_spec(spec)
        sys.modules["cmp_" + run_id] = mod
        spec.loader.exec_module(mod)
        got = mod.digest(mod.run())
        same = got == want
        bad += not same
        print(f"{label:14s} {'same' if same else 'DIFFERENT'}  recorded {want[:12]}  head {got[:12]}")
    print("all recorded results unchanged at HEAD" if not bad else f"{bad} experiment(s) differ: record as findings")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
