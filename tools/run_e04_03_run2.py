"""Run E04-03 run 2 (Amendment A1) with a manifest. python tools/run_e04_03_run2.py --operator uchak"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src")]
from tools.manifest import Run  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", required=True)
    a = ap.parse_args()
    spec = importlib.util.spec_from_file_location("e04r2", ROOT / "experiments" / "e04_03_run2_learning.py")
    e = importlib.util.module_from_spec(spec)
    sys.modules["e04r2"] = e
    spec.loader.exec_module(e)
    from matlab.policyfile import load_bundle
    b = load_bundle(ROOT / "policy")
    run = Run.start("E04-03R2", question="Does a counterparty that meets the same agent repeatedly learn its floor?",
                    chapter="5", operator=a.operator, seeds=[e.SEED + i for i in range(len(e.MARGINS))],
                    parameters={"command": "python tools/run_e04_03_run2.py --operator " + a.operator,
                                "margins": list(e.MARGINS), "negotiations_per_agent": e.N, "limit_pts": e.LIMIT_PTS},
                    policy={"kind": "signed_policy_file", "version": b.policy.version, "policy_sha256": b.policy.sha256,
                            "signing_key_id": b.signing_key_id},
                    inputs=["experiments/e04_03_run2_learning.py", "docs/specs/E04_03_amendment_A1.md"])
    r = e.run()
    text = e.report(r)
    (run.dir / "report.txt").write_text(text, encoding="utf-8")
    (run.dir / "results.json").write_text(json.dumps(r, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    m = run.finish(outputs={"report": run.dir / "report.txt", "results": run.dir / "results.json"},
                   assertions={"integrity_E04-03R2d_same_results_on_rerun": e.digest(r) == e.digest(e.run())},
                   controls={"E04-03R2b_pooled_final_block_within_5pt_limit": r["within_limit"]},   # E15-F02
                   measurements={"pooled_final_advantage_pts": r["pooled_final_advantage"], "within_limit": r["within_limit"],
                                 "results_sha256": e.digest(r)})
    print(text, end="")
    print(f"Run {run.dir.name}: citable {m['citable']}" + ("" if m["citable"] else " (" + "; ".join(m["not_citable_because"]) + ")")
          + f"; control acceptance {m['control_acceptance']}")
    return 0 if all(m["assertions"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
