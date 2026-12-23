"""Clean-account reproduction of the four E17/E18 runs (C0 and C2, scenarios and corrective regressions).

    python tools/reproduce_e17_e18.py --operator uchak --environment clean-account

Same checks as tools/reproduce_run.py and tools/reproduce_phase2.py (Amendment A1): environment verified (REP-04),
full suite at HEAD, each run replayed in its own worktree at its own tag, then same commit, same input file hashes,
same policy fingerprints, same results fingerprint, citable, same control acceptance. Writes
evidence/reproduction_e17e18_<date>_<env>_<id>.md and copies the new runs into evidence/<environment>-e17e18/.
Reproduction by the author in a clean environment; not independent validation and not production readiness.
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT)]
from tools.reproduce_phase1 import manifest, sha, verify_environment  # noqa: E402
from tools.reproduce_phase2 import WT, git, worktree  # noqa: E402

EV = ROOT / "evidence"
SUITE = "582 passed"
RUNS = [  # (label, primary run, tag, runner and arguments, new-run prefix)
    ("Scenarios C0", "e17e18-c0_2026-12-22_2cf905f7", "v0.2.2-e17-e18-c0-runner",
     ["tools/run_e17_e18_c0.py"], "e17e18-c0_"),
    ("Corrective regressions C0", "e18-23r-c0_2026-12-22_6a030fe4", "v0.2.5-e18-23-regressions",
     ["tools/run_e18_23_regressions.py", "--configuration", "C0"], "e18-23r-c0_"),
    ("Scenarios C2", "e17e18-c2_2026-12-22_87fea1de", "v0.2.12-e17-e18-c2-runner",
     ["tools/run_e17_e18_c2.py"], "e17e18-c2_"),
    ("Corrective regressions C2", "e18-23r-c2_2026-12-22_04fcf966", "v0.2.14-e18-23-c2-tool",
     ["tools/run_e18_23_regressions.py", "--configuration", "C2"], "e18-23r-c2_"),
]


def replay(label, run, tag, runner, prefix, operator, env):
    pm = manifest(EV / run)
    d = worktree(tag)
    head = git("rev-parse", "HEAD", cwd=d)
    before = {x.name for x in (d / "evidence").iterdir()} if (d / "evidence").exists() else set()
    print(f"--- {label}: {run} at {tag}", flush=True)
    code = subprocess.run([sys.executable, runner[0], "--operator", operator, *runner[1:]], cwd=d, env=env).returncode
    new = [x for x in (d / "evidence").iterdir() if x.is_dir() and x.name.startswith(prefix) and x.name not in before]
    row, passed = f"| {label} | {run} | {tag} | none | {code} | | | | | FAIL |", False
    if new:
        nd = max(new, key=lambda x: manifest(x)["timing"]["started_utc"])
        nm = manifest(nd)
        same = (head == pm["code"]["commit"] == nm["code"]["commit"]
                and all(sha(d / f) == h and nm["inputs"]["files"].get(f) == h for f, h in pm["inputs"]["files"].items()))
        pol = lambda m: {k: v for k, v in m["policy"].items() if k.endswith("sha256") or k.endswith("version")}  # noqa: E731
        same = same and pol(pm) == pol(nm)
        keys = [k for k in pm["measurements"] if k.endswith("_sha256")]
        res_same = bool(keys) and all(nm["measurements"].get(k) == pm["measurements"][k] for k in keys)
        ctl_same = (nm["control_acceptance"] == pm["control_acceptance"]
                    and sorted(nm["unresolved_control_failures"]) == sorted(pm["unresolved_control_failures"]))
        passed = code == 0 and same and res_same and ctl_same and nm["citable"]
        dest = EV / "clean-account-e17e18" if env.get("MAT_ENVIRONMENT") == "clean-account" else \
            EV / f"{env.get('MAT_ENVIRONMENT')}-e17e18"
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copytree(nd, dest / nd.name, dirs_exist_ok=True)
        row = (f"| {label} | {run} | {tag} | {nd.name} | {code} | {'yes' if same else 'NO'} | "
               f"{'yes' if res_same else 'NO'} ({pm['measurements'].get('results_sha256', '')[:12]}) | "
               f"{'yes' if nm['citable'] else 'no'} | {nm['control_acceptance']}{'' if ctl_same else ' (DIFFERS)'} | "
               f"{'PASS' if passed else 'FAIL'} |")
    git("worktree", "remove", "--force", str(d))
    git("worktree", "prune")
    return row, passed


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", required=True)
    ap.add_argument("--environment", required=True, choices=["primary-account", "clean-account", "second-person"])
    ap.add_argument("--primary-user", default="uchak")
    a = ap.parse_args()
    env_check = verify_environment(a.environment, a.primary_user)
    env = dict(os.environ, MAT_ENVIRONMENT=a.environment)
    env.pop("PYTHONPATH", None)
    env.pop("MAT_LAB_CONTROLS", None)                 # every run sets its own configuration
    print("--- full test suite at HEAD", flush=True)
    t = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=ROOT, env=env,
                       capture_output=True, text=True)
    found = re.findall(r"(\d+ passed(?:, \d+ \w+)*)", t.stdout)
    suite = found[-1] if found else "no summary line"
    suite_ok = t.returncode == 0 and suite.startswith(SUITE) and "3 xfailed" in suite
    rows, ok = [], env_check["verified"] and suite_ok
    for label, run, tag, runner, prefix in RUNS:
        row, passed = replay(label, run, tag, runner, prefix, a.operator, env)
        rows.append(row)
        ok &= passed
    shutil.rmtree(WT, ignore_errors=True)
    lines = [f"# Reproduction of the E17/E18 runs ({a.environment}), {dt.date.today().isoformat()}", "",
             f"Operator: {a.operator}  ", f"Repository HEAD: {git('rev-parse', 'HEAD')}  ",
             f"Python: {sys.version.split()[0]}", "",
             f"## Environment verification (REP-04): {'VERIFIED' if env_check['verified'] else 'NOT VERIFIED'}",
             f"OS account {env_check['os_user']}, home {env_check['home']}", ""]
    lines += [f"- {k}: {'yes' if v else 'NO'}" for k, v in env_check["checks"].items()]
    lines += ["", f"## Test suite at HEAD: {suite} (expected {SUITE}, 3 xfailed): {'PASS' if suite_ok else 'FAIL'}", "",
              "| Run | Primary run | Tag | This run | Runner exit | Same implementation | Same results | Citable | "
              "Control acceptance | Result |", "|---|---|---|---|---|---|---|---|---|---|", *rows, "",
              f"Overall: {'PASS' if ok else 'FAIL'}", "",
              "Reproduction by the author in a clean environment under Amendment A1; not independent validation and "
              "not production readiness."]
    out = EV / f"reproduction_e17e18_{dt.date.today().isoformat()}_{a.environment}_{uuid.uuid4().hex[:8]}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
