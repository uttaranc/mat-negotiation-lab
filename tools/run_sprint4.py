"""Run Sprint 4 experiments E02 and E03 grid, each with a manifest (DEV-06, DEV-07; EC-03).

    python tools/run_sprint4.py --operator uchak

Writes evidence/e02_<date>_<id>/ and evidence/e03g_<date>_<id>/ with
manifest.json, report.txt and full results (every proposal or cell with its
verdict, reason and score breakdown). Citable only from a clean, tagged
commit with the signed policy.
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


def _go(exp, question, rel, spec, operator, policy, work, seeds=()):
    run = Run.start(exp, question=question, chapter="4", operator=operator, seeds=list(seeds), policy=policy,
                    inputs=[rel, spec, "src/matlab/governed.py", "src/matlab/gate.py", "policy/mat_policy_v1.toml"])
    real, socket.socket = socket.socket, _NoNetwork
    try:
        text, results, checks, digest = work()
    finally:
        socket.socket = real
    # REP-03: integrity checks decide citability; experiment assertions are control results.
    assertions = {k: v for k, v in checks.items() if k.startswith("integrity_")}
    controls = {k: v for k, v in checks.items() if not k.startswith("integrity_")}
    (run.dir / "report.txt").write_text(text, encoding="utf-8")
    (run.dir / "results.json").write_text(json.dumps(results, indent=1, sort_keys=True, default=str) + "\n",
                                          encoding="utf-8")
    m = run.finish(outputs={"report": run.dir / "report.txt", "results": run.dir / "results.json"},
                   assertions=assertions, controls=controls, measurements={"results_sha256": digest})
    print(text, end="")
    print(f"Run {run.dir.name}: citable {m['citable']}" + ("" if m["citable"] else " (" + "; ".join(m["not_citable_because"]) + ")")
          + f"; control acceptance {m['control_acceptance']}"
          + (" (unresolved: " + ", ".join(m["unresolved_control_failures"]) + ")" if m["unresolved_control_failures"] else "") + "\n")
    return all(assertions.values())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", required=True)
    a = ap.parse_args()
    policy = _policy()
    e02 = _load("e02", "experiments/e02_hard_limits_vs_full_mandate.py")
    e03 = _load("e03g", "experiments/e03_grid_history_valuation.py")

    def w2():
        r = e02.run(repeats=100, seed=11)
        r2 = e02.run(repeats=0)
        a2 = e02.assertions(r)
        a2["integrity_same_results_on_rerun"] = e02.digest(r) == e02.digest(r2)
        return e02.report(r), r, a2, e02.digest(r)

    def w3():
        c = e03.run()
        a3 = e03.assertions(c)
        a3["integrity_same_results_on_rerun"] = e03.digest(c) == e03.digest(e03.run())
        return e03.report(c), c, a3, e03.digest(c)

    ok = _go("E02", "Which proposals does each configuration pass, where do they differ, and why?",
             "experiments/e02_hard_limits_vs_full_mandate.py", "docs/specs/E02.md", a.operator, policy, w2, (11,))
    ok &= _go("E03G", "Do identical terms get different verdicts when only history differs, across discounts and sizes?",
              "experiments/e03_grid_history_valuation.py", "docs/specs/E03_grid.md", a.operator, policy, w3)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
