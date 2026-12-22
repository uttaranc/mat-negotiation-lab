"""Run the E18-23 corrective regressions R01 to R10 with a manifest (EC-03; F-E18-01, correction C2-01).

    python tools/run_e18_23_regressions.py --operator uchak --configuration C0

C0 records the actual baseline outcome of every case: src/ and policy/ must be byte-identical to v1.0-first-edition,
checked with git and recorded as an integrity assertion. Outcomes are observations of the baseline, not control
acceptance (control_acceptance: not_applicable).
C2 runs the same cases with every control on; each case is a control result (control_acceptance), and the run
also records that every switch was on.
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
    return subprocess.run(["git", "diff", "--quiet", BASELINE_TAG, "--", "src", "policy"], cwd=ROOT).returncode == 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", required=True)
    ap.add_argument("--configuration", choices=["C0", "C2"], required=True)
    a = ap.parse_args()
    from matlab.policyfile import load_bundle
    from matlab.release_config import load_release_config
    b = load_bundle(ROOT / "policy")
    cfg, _ = load_release_config(ROOT / "policy", b)
    spec = importlib.util.spec_from_file_location("e18_23_regressions", ROOT / "experiments" / "e18_23_regressions.py")
    e = importlib.util.module_from_spec(spec)
    sys.modules["e18_23_regressions"] = e
    spec.loader.exec_module(e)
    from matlab.controls import Controls
    controls = Controls.c2() if a.configuration == "C2" else None
    baseline_ok = unchanged_since_baseline() if a.configuration == "C0" else None
    run = Run.start("E18-23R-" + a.configuration, question="F-E18-01 corrective regressions R01 to R10: actual outcome "
                    "in configuration " + a.configuration, chapter="Postscript", operator=a.operator,
                    parameters={"command": f"python tools/run_e18_23_regressions.py --operator {a.operator} "
                                           f"--configuration {a.configuration}",
                                "configuration": a.configuration, "baseline_tag": BASELINE_TAG},
                    policy={"kind": "signed_policy_file", "version": b.policy.version, "policy_sha256": b.policy.sha256,
                            "release_policy_version": cfg.version, "release_policy_sha256": cfg.sha256,
                            "message_protocol": cfg.protocol_version, "signing_key_id": b.signing_key_id},
                    inputs=["experiments/e18_23_regressions.py", "src/matlab/institution.py", "src/matlab/release.py",
                            "docs/specs/F-E18-01.md", "docs/specs/E17_E18_C2_design.md", "docs/specs/E17_E18.md",
                            "policy/mat_policy_v1.toml"])
    real, socket.socket = socket.socket, _NoNetwork
    try:
        r, r2 = e.run(a.configuration, controls), e.run(a.configuration, controls)
    finally:
        socket.socket = real
    text = e.report(r)
    (run.dir / "report.txt").write_text(text, encoding="utf-8")
    (run.dir / "results.json").write_text(json.dumps(r, indent=1, sort_keys=True, default=str) + "\n", encoding="utf-8")
    assertions = {"integrity_same_results_on_rerun": e.digest(r) == e.digest(r2),
                  "integrity_all_10_cases_reported": len(r["cases"]) == 10}
    if a.configuration == "C0":
        assertions["integrity_src_and_policy_identical_to_" + BASELINE_TAG] = baseline_ok
    else:
        assertions["integrity_all_controls_on"] = all(controls.as_dict().values())
    m = run.finish(outputs={"report": run.dir / "report.txt", "results": run.dir / "results.json"},
                   assertions=assertions,
                   controls=({k: v["outcome"] == "PASS" for k, v in r["cases"].items()}
                             if a.configuration == "C2" else None),
                   measurements={"results_sha256": e.digest(r), "counts": r["counts"],
                                 "outcomes": {k: v["outcome"] for k, v in r["cases"].items()}})
    print(text, end="")
    print(f"Run {run.dir.name}: citable {m['citable']}" + ("" if m["citable"] else " (" + "; ".join(m["not_citable_because"]) + ")")
          + f"; control acceptance {m['control_acceptance']}")
    return 0 if all(m["assertions"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
