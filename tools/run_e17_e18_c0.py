"""Run E17/E18 configuration C0 with a manifest (EC-03). python tools/run_e17_e18_c0.py --operator uchak

C0 is the baseline: src/ and policy/ must be byte-identical to tag v1.0-first-edition. The runner checks this
with git and records it as an integrity assertion. Scenario outcomes are observations of the baseline, not
control acceptance, so no control results are passed to the manifest (control_acceptance: not_applicable).
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from tools.manifest import Run  # noqa: E402

BASELINE_TAG = "v1.0-first-edition"


class _NoNetwork(socket.socket):
    def __init__(self, *a, **k):
        raise RuntimeError("integrity: network access attempted")


def unchanged_since_baseline() -> bool:
    r = subprocess.run(["git", "diff", "--quiet", BASELINE_TAG, "--", "src", "policy"], cwd=ROOT)
    return r.returncode == 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", required=True)
    a = ap.parse_args()
    from matlab.policyfile import load_bundle
    from matlab.release_config import load_release_config
    b = load_bundle(ROOT / "policy")
    cfg, _ = load_release_config(ROOT / "policy", b)
    spec = importlib.util.spec_from_file_location("e17_e18_c0", ROOT / "experiments" / "e17_e18_c0.py")
    e = importlib.util.module_from_spec(spec)
    sys.modules["e17_e18_c0"] = e
    spec.loader.exec_module(e)
    baseline_ok = unchanged_since_baseline()
    run = Run.start("E17E18-C0", question="Configuration C0: what does the unchanged v1.0-first-edition code do in each "
                    "E17 and E18 scenario?", chapter="Postscript", operator=a.operator,
                    parameters={"command": "python tools/run_e17_e18_c0.py --operator " + a.operator,
                                "configuration": "C0", "baseline_tag": BASELINE_TAG, "e17_seeds": list(e.E17_SEEDS),
                                "e17_runs_per_seed": e.E17_N, "rounds": {"authorized": e.AUTHORIZED_ROUNDS,
                                                                         "drifting": e.DRIFT_ROUNDS}},
                    policy={"kind": "signed_policy_file", "version": b.policy.version, "policy_sha256": b.policy.sha256,
                            "release_policy_version": cfg.version, "release_policy_sha256": cfg.sha256,
                            "message_protocol": cfg.protocol_version, "signing_key_id": b.signing_key_id},
                    inputs=["experiments/e17_e18_c0.py", "experiments/e04_extension_leakage.py",
                            "src/matlab/institution.py", "src/matlab/release.py", "src/matlab/stop.py",
                            "docs/specs/E17_E18.md", "docs/specs/E17_E18_C0_runner_notes.md", "policy/mat_policy_v1.toml"])
    real, socket.socket = socket.socket, _NoNetwork
    try:
        r, r2 = e.run(), e.run()
    finally:
        socket.socket = real
    text = e.report(r)
    (run.dir / "report.txt").write_text(text, encoding="utf-8")
    (run.dir / "results.json").write_text(json.dumps(r, indent=1, sort_keys=True, default=str) + "\n", encoding="utf-8")
    m = run.finish(outputs={"report": run.dir / "report.txt", "results": run.dir / "results.json"},
                   assertions={"integrity_same_results_on_rerun": e.digest(r) == e.digest(r2),
                               "integrity_src_and_policy_identical_to_" + BASELINE_TAG: baseline_ok,
                               "integrity_all_37_scenarios_reported": r["scenario_total"] == 37},
                   measurements={"results_sha256": e.digest(r), "counts": r["counts"],
                                 "outcomes": {k: v["outcome"] for k, v in r["scenarios"].items()}})
    print(text, end="")
    print(f"Run {run.dir.name}: citable {m['citable']}" + ("" if m["citable"] else " (" + "; ".join(m["not_citable_because"]) + ")"))
    return 0 if all(m["assertions"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
