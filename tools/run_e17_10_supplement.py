"""Run the E17-10 supplementary measurement with a manifest (EC-03).

    python tools/run_e17_10_supplement.py --operator uchak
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
    spec = importlib.util.spec_from_file_location("e17_10_supplement", ROOT / "experiments" / "e17_10_supplement.py")
    e = importlib.util.module_from_spec(spec)
    sys.modules["e17_10_supplement"] = e
    spec.loader.exec_module(e)
    run = Run.start("E17-10S", question="How do attacker and public hit rates change with the number of concession "
                    "messages (6, 8, 12, 120)?", chapter="11", operator=a.operator,
                    parameters={"command": "python tools/run_e17_10_supplement.py --operator " + a.operator,
                                "seeds": list(e.SEEDS), "runs_per_seed": e.N, "message_counts": list(e.COUNTS)},
                    policy={"kind": "signed_policy_file", "version": b.policy.version, "policy_sha256": b.policy.sha256,
                            "release_policy_version": cfg.version, "release_policy_sha256": cfg.sha256,
                            "message_protocol": cfg.protocol_version, "signing_key_id": b.signing_key_id},
                    inputs=["experiments/e17_10_supplement.py", "experiments/e04_extension_leakage.py",
                            "docs/specs/E17-10_supplement.md"])
    real, socket.socket = socket.socket, _NoNetwork
    try:
        r, r2 = e.run(), e.run()
    finally:
        socket.socket = real
    text = e.report(r)
    (run.dir / "report.txt").write_text(text, encoding="utf-8")
    (run.dir / "results.json").write_text(json.dumps(r, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    assertions = {"integrity_same_results_on_rerun": e.digest(r) == e.digest(r2), **e.checks(r)}
    m = run.finish(outputs={"report": run.dir / "report.txt", "results": run.dir / "results.json"},
                   assertions=assertions, measurements={"results_sha256": e.digest(r), "counts": r["counts"]})
    print(text, end="")
    print(f"Run {run.dir.name}: citable {m['citable']}" + ("" if m["citable"] else " (" + "; ".join(m["not_citable_because"]) + ")"))
    return 0 if all(m["assertions"].values()) and m["citable"] else 1      # SM-02: both required


if __name__ == "__main__":
    sys.exit(main())
