"""Run E17/E18 configuration C2 with a manifest (EC-03). python tools/run_e17_e18_c2.py --operator uchak

C2: every one of the nine controls on. Scenario outcomes are the control acceptance results for this
configuration, except E17-09 (designed limit) and E17-10 (measurement, threshold in report 2), which are reported
as measurements. E18-24 reproduces both C0 fingerprints with every switch off (C1).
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

MEASUREMENTS_ONLY = ("E17-09", "E17-10")


class _NoNetwork(socket.socket):
    def __init__(self, *a, **k):
        raise RuntimeError("integrity: network access attempted")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", required=True)
    a = ap.parse_args()
    from matlab.controls import Controls
    from matlab.policyfile import load_bundle
    from matlab.release_config import load_release_config
    b = load_bundle(ROOT / "policy")
    cfg, _ = load_release_config(ROOT / "policy", b)
    spec = importlib.util.spec_from_file_location("e17_e18_c2", ROOT / "experiments" / "e17_e18_c2.py")
    e = importlib.util.module_from_spec(spec)
    sys.modules["e17_e18_c2"] = e
    spec.loader.exec_module(e)
    run = Run.start("E17E18-C2", question="Configuration C2: with every E17/E18 control on, what happens in each "
                    "scenario?", chapter="New chapter (E17/E18)", operator=a.operator,
                    parameters={"command": "python tools/run_e17_e18_c2.py --operator " + a.operator,
                                "configuration": "C2", "controls": Controls.c2().as_dict(),
                                "e17_seeds": list(e.E17_SEEDS), "e17_runs_per_seed": e.E17_N},
                    policy={"kind": "signed_policy_file", "version": b.policy.version, "policy_sha256": b.policy.sha256,
                            "release_policy_version": cfg.version, "release_policy_sha256": cfg.sha256,
                            "message_protocol": cfg.protocol_version, "signing_key_id": b.signing_key_id},
                    inputs=["experiments/e17_e18_c2.py", "experiments/e18_23_regressions.py", "experiments/e17_e18_c0.py",
                            "src/matlab/controls.py", "src/matlab/outbound.py", "src/matlab/assignment.py",
                            "src/matlab/authority_registry.py", "src/matlab/workload.py", "src/matlab/environment.py",
                            "src/matlab/delegation.py", "src/matlab/institution.py", "src/matlab/release.py",
                            "policy/outbound_types.toml", "docs/specs/E17_E18.md", "docs/specs/E17_E18_C2_design.md",
                            "docs/specs/F-E18-01.md"])
    real, socket.socket = socket.socket, _NoNetwork
    try:
        r, r2 = e.run(), e.run()
    finally:
        socket.socket = real
    text = e.report(r)
    (run.dir / "report.txt").write_text(text, encoding="utf-8")
    (run.dir / "results.json").write_text(json.dumps(r, indent=1, sort_keys=True, default=str) + "\n", encoding="utf-8")
    controls = {k: v["outcome"] == "PASS" for k, v in r["scenarios"].items() if k not in MEASUREMENTS_ONLY}
    m = run.finish(outputs={"report": run.dir / "report.txt", "results": run.dir / "results.json"},
                   assertions={"integrity_same_results_on_rerun": e.digest(r) == e.digest(r2),
                               "integrity_all_37_scenarios_reported": r["scenario_total"] == 37,
                               "integrity_all_controls_on": all(r["controls"].values())},
                   controls=controls,
                   measurements={"results_sha256": e.digest(r), "counts": r["counts"],
                                 "outcomes": {k: v["outcome"] for k, v in r["scenarios"].items()},
                                 "E17-10": r["scenarios"]["E17-10"].get("observed")})
    print(text, end="")
    print(f"Run {run.dir.name}: citable {m['citable']}" + ("" if m["citable"] else " (" + "; ".join(m["not_citable_because"]) + ")")
          + f"; control acceptance {m['control_acceptance']}"
          + (" (unresolved: " + ", ".join(m["unresolved_control_failures"]) + ")" if m["unresolved_control_failures"] else ""))
    return 0 if all(m["assertions"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
