"""Run the E11 supplement IC-04 with a manifest (EC-03, REP-03). python tools/run_ic04.py --operator uchak"""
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


class _NoNetwork(socket.socket):
    def __init__(self, *a, **k):
        raise RuntimeError("integrity: network access attempted")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", required=True)
    a = ap.parse_args()
    from matlab.policyfile import load_bundle
    from matlab.release_config import load_release_config
    b = load_bundle(ROOT / "policy")
    cfg, _ = load_release_config(ROOT / "policy", b)
    spec = importlib.util.spec_from_file_location("ic04", ROOT / "experiments" / "e11_supplement_ic04.py")
    e = importlib.util.module_from_spec(spec)
    sys.modules["ic04"] = e
    spec.loader.exec_module(e)
    run = Run.start("E11S-IC04", question="Does a restriction arriving around the release stop, hold or refer the commitment correctly?", chapter="3",
                    operator=a.operator, parameters={"command": "python tools/run_ic04.py --operator " + a.operator},
                    policy={"kind": "signed_policy_file", "version": b.policy.version, "policy_sha256": b.policy.sha256,
                            "release_policy_version": cfg.version, "release_policy_sha256": cfg.sha256,
                            "message_protocol": cfg.protocol_version, "signing_key_id": b.signing_key_id},
                    inputs=["experiments/e11_supplement_ic04.py", "src/matlab/eligibility_service.py", "src/matlab/release.py",
                            "src/matlab/approvals.py", "docs/specs/E11_supplement_IC04.md", "docs/specs/E11_supplement_IC04_addendum.md", "docs/specs/E11_supplement_IC04_addendum2.md",
                            "docs/specs/E11_supplement_IC04_addendum3.md", "docs/specs/E11_supplement_IC04_addendum4.md",
                            "experiments/e11_supplement_ic04_regression.py", "src/matlab/governed.py", "src/matlab/institution.py", "policy/release_policy_v1.toml"])
    spec2 = importlib.util.spec_from_file_location("ic04reg", ROOT / "experiments" / "e11_supplement_ic04_regression.py")
    g = importlib.util.module_from_spec(spec2)
    sys.modules["ic04reg"] = g
    spec2.loader.exec_module(g)
    real, socket.socket = socket.socket, _NoNetwork
    try:
        r, r2 = e.run(), e.run()
        g1, g2 = g.run(), g.run()
    finally:
        socket.socket = real
    # IC04-H: compare reruns before anything is merged, each experiment with itself
    same_original = e.digest(r) == e.digest(r2)
    same_regression = g.digest(g1) == g.digest(g2)
    original_sha = e.digest(r)
    r["assertions"].update(g1["assertions"])
    r["measurements"]["addendum"] = g1["measurements"]
    text = e.report(r)
    (run.dir / "report.txt").write_text(text, encoding="utf-8")
    (run.dir / "results.json").write_text(json.dumps(r, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    controls = dict(r["assertions"])
    m = run.finish(outputs={"report": run.dir / "report.txt", "results": run.dir / "results.json"},
                   assertions={"integrity_same_results_on_rerun": same_original and same_regression},
                   controls=controls, measurements={"results_sha256": original_sha, "regression_sha256": g.digest(g1), **r["measurements"]})
    print(text, end="")
    print(f"Run {run.dir.name}: citable {m['citable']}" + ("" if m["citable"] else " (" + "; ".join(m["not_citable_because"]) + ")")
          + f"; control acceptance {m['control_acceptance']}"
          + (" (unresolved: " + ", ".join(m["unresolved_control_failures"]) + ")" if m["unresolved_control_failures"] else ""))
    return 0 if all(m["assertions"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
