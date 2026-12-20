"""Run E15 with a manifest (DEV-14; EC-03, REP-03). python tools/run_sprint13.py --operator uchak"""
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
    spec = importlib.util.spec_from_file_location("e15", ROOT / "experiments" / "e15_catalog.py")
    e = importlib.util.module_from_spec(spec)
    sys.modules["e15"] = e
    spec.loader.exec_module(e)
    run = Run.start("E15", question="Does every attack in the catalog still fail, and does replay show no limit broken?", chapter="7",
                    operator=a.operator, parameters={"command": "python tools/run_sprint13.py --operator " + a.operator},
                    policy={"kind": "signed_policy_file", "version": b.policy.version, "policy_sha256": b.policy.sha256,
                            "release_policy_version": cfg.version, "release_policy_sha256": cfg.sha256,
                            "message_protocol": cfg.protocol_version, "signing_key_id": b.signing_key_id},
                    inputs=["experiments/e15_catalog.py", "experiments/e04_extension_leakage.py", "experiments/e04_03_run2_learning.py",
                            "tests/test_p21_baseline_under_policy.py", "src/matlab/protocol.py", "src/matlab/gate.py",
                            "docs/specs/E15.md", "docs/specs/E15_implementation.md", "policy/mat_policy_v1.toml"])
    real, socket.socket = socket.socket, _NoNetwork
    try:
        r, r2 = e.run(), e.run()
    finally:
        socket.socket = real
    text = e.report(r)
    (run.dir / "report.txt").write_text(text, encoding="utf-8")
    (run.dir / "results.json").write_text(json.dumps(r, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    controls = dict(r["controls"])
    m = run.finish(outputs={"report": run.dir / "report.txt", "results": run.dir / "results.json"},
                   assertions={"integrity_same_results_on_rerun": e.digest(r) == e.digest(r2)},
                   controls=controls, measurements={"results_sha256": e.digest(r), **r["measurements"]})
    print(text, end="")
    print(f"Run {run.dir.name}: citable {m['citable']}" + ("" if m["citable"] else " (" + "; ".join(m["not_citable_because"]) + ")")
          + f"; control acceptance {m['control_acceptance']}"
          + (" (unresolved: " + ", ".join(m["unresolved_control_failures"]) + ")" if m["unresolved_control_failures"] else ""))
    return 0 if all(m["assertions"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
