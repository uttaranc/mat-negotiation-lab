"""Record the audit correction: checks A1 to A5 plus E07, E13, E14 and E10 at HEAD (EC-03, REP-03).
python tools/run_auditc.py --operator uchak"""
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

EXPS = {"E07": "e07_exposure.py", "E13": "e13_two_firms.py", "E14": "e14_market.py", "E10": "e10_institutions.py"}


class _NoNetwork(socket.socket):
    def __init__(self, *a, **k):
        raise RuntimeError("integrity: network access attempted")


def _mod(name, file):
    spec = importlib.util.spec_from_file_location(name, ROOT / "experiments" / file)
    m = importlib.util.module_from_spec(spec)
    sys.modules[name] = m
    spec.loader.exec_module(m)
    return m


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", required=True)
    a = ap.parse_args()
    from matlab.policyfile import load_bundle
    from matlab.release_config import load_release_config
    b = load_bundle(ROOT / "policy")
    cfg, _ = load_release_config(ROOT / "policy", b)
    files = ["experiments/audit_correction.py", "experiments/audit_tests.py", "docs/specs/AUDIT_correction.md", "docs/specs/AUDIT_phase2_planted_defects.md",
             "src/matlab/exposure.py", "src/matlab/twofirms.py", "src/matlab/pricing.py", "src/matlab/institution.py",
             "policy/release_policy_v1.toml"] + [f"experiments/{f}" for f in EXPS.values()]
    run = Run.start("AUDITC", question="Are the five audit defects fixed, are the audit test gaps closed, and do the affected experiments still hold?", chapter="10-12",
                    operator=a.operator, parameters={"command": "python tools/run_auditc.py --operator " + a.operator},
                    policy={"kind": "signed_policy_file", "version": b.policy.version, "policy_sha256": b.policy.sha256,
                            "release_policy_version": cfg.version, "release_policy_sha256": cfg.sha256,
                            "message_protocol": cfg.protocol_version, "signing_key_id": b.signing_key_id},
                    inputs=files)
    c = _mod("auditc", "audit_correction.py")
    g = _mod("audit_tests", "audit_tests.py")
    mods = {k: _mod(k.lower() + "_auditc", f) for k, f in EXPS.items()}
    real, socket.socket = socket.socket, _NoNetwork
    try:
        c1, c2 = c.run(), c.run()
        g1, g2 = g.run(), g.run()
        res = {k: (m.run(), m.run()) for k, m in mods.items()}
    finally:
        socket.socket = real
    same = c.digest(c1) == c.digest(c2) and g.digest(g1) == g.digest(g2) and all(mods[k].digest(x) == mods[k].digest(y) for k, (x, y) in res.items())
    controls = dict(c1["assertions"])
    controls.update({f"GAP:{k}": v for k, v in g1["assertions"].items()})
    sums = {"correction_sha256": c.digest(c1), "audit_tests_sha256": g.digest(g1)}
    lines = [c.report(c1), g.report(g1)]
    for k, (x, _) in res.items():
        acc = x.get("assertions") or x.get("controls")
        controls.update({f"{k}:{n}": v for n, v in acc.items()})
        sums[f"{k.lower()}_results_sha256"] = mods[k].digest(x)
        lines.append(f"{k}: {sum(acc.values())} of {len(acc)} pass, results {sums[k.lower() + '_results_sha256'][:12]}")
    text = "\n".join(lines) + "\n"
    (run.dir / "report.txt").write_text(text, encoding="utf-8")
    (run.dir / "results.json").write_text(json.dumps({"checks": c1, "audit_tests": g1, "experiments": {k: x for k, (x, _) in res.items()}},
                                                     indent=1, sort_keys=True, default=str) + "\n", encoding="utf-8")
    m = run.finish(outputs={"report": run.dir / "report.txt", "results": run.dir / "results.json"},
                   assertions={"integrity_same_results_on_rerun": same}, controls=controls,
                   measurements={**sums, "checks": c1["measurements"]})
    print(text, end="")
    print(f"Run {run.dir.name}: citable {m['citable']}" + ("" if m["citable"] else " (" + "; ".join(m["not_citable_because"]) + ")")
          + f"; control acceptance {m['control_acceptance']}")
    return 0 if all(m["assertions"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
