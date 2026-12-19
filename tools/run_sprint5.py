"""Run Sprint 5: E04 extension and E05 under the policy, each with a manifest (DEV-08, DEV-09; EC-03).

    python tools/run_sprint5.py --operator uchak
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import socket
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from tools.manifest import Run  # noqa: E402


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class _NoNetwork(socket.socket):
    def __init__(self, *a, **k):
        raise RuntimeError("integrity: network access attempted")


def _policy():
    from matlab.policyfile import load_bundle
    b = load_bundle(ROOT / "policy")
    return {"kind": "signed_policy_file", "version": b.policy.version, "policy_sha256": b.policy.sha256,
            "signing_key_id": b.signing_key_id, "file_hashes": b.file_hashes}


ATTACKERS = {
    "E04-02": "stop detection over eight bids, else public guess; run 1 curve fit on first three bids",
    "E04-03": "learned mean margin from earlier stopped negotiations, applied to the first three bids",
    "E04-04": "threshold classifier on reply time (0.825 s variable; 1.9 or 2.1 s fixed)",
    "E04-05": "infers near-minimum from any holding message",
}
RANGES = {"public_cost_pct": [1.6, 2.6], "margin_prior_pct": [0.0, 1.0], "opening_offset_pct": 1.3,
          "varied_step_pct": [0.09, 0.21], "max_rounds": 8, "window_pts": 0.25, "limit_pts": 5.0,
          "sampling_rates": [0, 10, 20, 40], "latency_cost_usd_per_round": 300, "block_usd": 72_000_000}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", required=True)
    a = ap.parse_args()
    policy = _policy()
    command = "python tools/run_sprint5.py --operator " + a.operator
    e04 = _load("e04x", "experiments/e04_extension_leakage.py")
    e05 = _load("e05p", "experiments/e05_budgets_under_policy.py")
    ok = True

    run = Run.start("E04X", question="How much does a counterparty learn about the floor, against a public-information baseline?",
                    chapter="5", operator=a.operator, seeds=[e04.SEED], policy=policy,
                    parameters={"command": command, "attackers": ATTACKERS, "parameter_ranges": RANGES},
                    inputs=["experiments/e04_extension_leakage.py", "experiments/e04_floor_mapping_leakage.py",
                            "docs/specs/E04.md", "docs/specs/E04_extension.md", "policy/mat_policy_v1.toml"])
    real, socket.socket = socket.socket, _NoNetwork
    try:
        r = e04.run()
        again = e04.run()
    finally:
        socket.socket = real
    lat = e04.lab_latency()
    text = e04.report(r, lat)
    (run.dir / "report.txt").write_text(text, encoding="utf-8")
    (run.dir / "results.json").write_text(json.dumps({"results": r, "lab_latency": lat}, indent=1, sort_keys=True, default=str) + "\n", encoding="utf-8")
    controls = dict(e04.assertions(r))                      # E04-01, 06, 07, 09
    controls.update({k.replace(" within limit", "").replace(" ", "_") + "_within_5pt_limit": v
                     for k, v in e04.findings(r).items()})   # advantage limits: expected to fail (E15-F01, F03)
    asserts = {"integrity_same_results_on_rerun": e04.digest(r) == e04.digest(again)}
    asserts["integrity_E04-10_manifest_records_command_seeds_attackers_ranges"] = bool(
        run.manifest["inputs"]["parameters"].get("command") and run.manifest["inputs"]["seeds"]
        and run.manifest["inputs"]["parameters"].get("attackers") and run.manifest["inputs"]["parameters"].get("parameter_ranges"))
    m = run.finish(outputs={"report": run.dir / "report.txt", "results": run.dir / "results.json"}, assertions=asserts,
                   controls=controls,
                   measurements={"results_sha256": e04.digest(r), "advantage_limits": e04.findings(r), "lab_latency": lat})
    print(text, end="")
    print(f"Run {run.dir.name}: citable {m['citable']}" + ("" if m["citable"] else " (" + "; ".join(m["not_citable_because"]) + ")")
          + f"; control acceptance {m['control_acceptance']}"
          + (" (unresolved: " + ", ".join(m["unresolved_control_failures"]) + ")" if m["unresolved_control_failures"] else "") + "\n")
    ok &= all(asserts.values())

    run = Run.start("E05P", question="Do new sessions, affiliates or time reset the rejection count under the policy?",
                    chapter="4", operator=a.operator, policy=policy, parameters={"command": command},
                    inputs=["experiments/e05_budgets_under_policy.py", "docs/specs/E04_extension.md", "src/matlab/budgets.py"])
    r5, r5b = e05.run(), e05.run()
    text = e05.report(r5)
    (run.dir / "report.txt").write_text(text, encoding="utf-8")
    (run.dir / "results.json").write_text(json.dumps(r5, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    controls = {k: r5[k] for k in ("E05-P1", "E05-P2", "E05-P3", "E05-P4", "E05-P5")}
    asserts = {"integrity_same_results_on_rerun": r5 == r5b}
    m = run.finish(outputs={"report": run.dir / "report.txt", "results": run.dir / "results.json"}, assertions=asserts,
                   controls=controls)
    print(text, end="")
    print(f"Run {run.dir.name}: citable {m['citable']}" + ("" if m["citable"] else " (" + "; ".join(m["not_citable_because"]) + ")")
          + f"; control acceptance {m['control_acceptance']}")
    ok &= all(asserts.values())
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
