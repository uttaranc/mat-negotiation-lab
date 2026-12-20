"""Reproduce the IC-04 run from its own tag in a clean environment (Amendment A1).

    python tools/reproduce_ic04.py --operator uchak --environment clean-account

Same checks as tools/reproduce_phase2.py, for one run: environment verified (REP-04), full test suite at HEAD,
the run replayed in a worktree at its own tag, then same commit, same input file hashes, same policy
fingerprints, same original and regression result fingerprints, citable, same control acceptance.
Writes evidence/ic04_reproduction_<date>_<environment>_<id>.md and copies the new run into
evidence/<environment>-ic04/. Reproduction by the author; not independent validation.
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
PRIMARY = ("e11s-ic04_2026-12-19_a28d0380", "v0.1.0-dev22-ic04", "tools/run_ic04.py", "e11s-ic04_")
EXPECTED_SUITE = "440 passed"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", required=True)
    ap.add_argument("--environment", required=True, choices=["primary-account", "clean-account", "second-person"])
    ap.add_argument("--primary-user", default="uchak")
    a = ap.parse_args()
    env_check = verify_environment(a.environment, a.primary_user)
    env = dict(os.environ, MAT_ENVIRONMENT=a.environment)
    env.pop("PYTHONPATH", None)
    print("--- full test suite at HEAD", flush=True)
    t = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=ROOT, env=env,
                       capture_output=True, text=True)
    found = re.findall(r"(\d+ passed(?:, \d+ \w+)*)", t.stdout)
    suite = found[-1] if found else "no summary line"
    suite_ok = t.returncode == 0 and suite.startswith(EXPECTED_SUITE) and "3 xfailed" in suite

    pid, tag, runner, prefix = PRIMARY
    pm = manifest(EV / pid)
    d = worktree(tag)
    head = git("rev-parse", "HEAD", cwd=d)
    before = {x.name for x in (d / "evidence").iterdir()} if (d / "evidence").exists() else set()
    print(f"--- IC-04 at {tag}", flush=True)
    code = subprocess.run([sys.executable, runner, "--operator", a.operator], cwd=d, env=env).returncode
    new = [x for x in (d / "evidence").iterdir() if x.is_dir() and x.name.startswith(prefix) and x.name not in before]
    ok = env_check["verified"] and suite_ok and bool(new) and code == 0
    row = "| IC-04 | none | | | | | FAIL |"
    if new:
        nd = max(new, key=lambda x: manifest(x)["timing"]["started_utc"])
        nm = manifest(nd)
        commit_same = head == pm["code"]["commit"] == nm["code"]["commit"]
        files_same = all(sha(d / f) == h and nm["inputs"]["files"].get(f) == h for f, h in pm["inputs"]["files"].items())
        pol = lambda m: {k: v for k, v in m["policy"].items() if k.endswith("sha256") or k.endswith("version")}
        same = commit_same and files_same and pol(pm) == pol(nm)
        res_same = all(nm["measurements"].get(k) == pm["measurements"].get(k) is not None
                       for k in ("results_sha256", "regression_sha256"))
        ctl_same = (nm["control_acceptance"] == pm["control_acceptance"]
                    and sorted(nm["unresolved_control_failures"]) == sorted(pm["unresolved_control_failures"]))
        passed = code == 0 and same and res_same and ctl_same and nm["citable"]
        ok &= passed
        dest = EV / f"{a.environment}-ic04"
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copytree(nd, dest / nd.name, dirs_exist_ok=True)
        row = (f"| IC-04 | {pid} | {tag} | {nd.name} | {code} | {'yes' if same else 'NO'} | {'yes' if res_same else 'NO'} | "
               f"{'yes' if nm['citable'] else 'no'} | {nm['control_acceptance']}{'' if ctl_same else ' (DIFFERS)'} | {'PASS' if passed else 'FAIL'} |")
    git("worktree", "remove", "--force", str(d))
    git("worktree", "prune")
    shutil.rmtree(WT, ignore_errors=True)
    lines = [f"# IC-04 reproduction ({a.environment}), {dt.date.today().isoformat()}", "",
             f"Operator: {a.operator}  ", f"Repository HEAD: {git('rev-parse', 'HEAD')}  ", f"Python: {sys.version.split()[0]}", "",
             f"## Environment verification (REP-04): {'VERIFIED' if env_check['verified'] else 'NOT VERIFIED'}",
             f"OS account {env_check['os_user']}, home {env_check['home']}", ""]
    lines += [f"- {k}: {'yes' if v else 'NO'}" for k, v in env_check["checks"].items()]
    lines += ["", f"## Test suite at HEAD: {suite} (expected {EXPECTED_SUITE}, 3 xfailed): {'PASS' if suite_ok else 'FAIL'}", "",
              "| Run | Primary run | Tag | This run | Runner exit | Same implementation | Same results (original and regression) | Citable | Control acceptance | Result |",
              "|---|---|---|---|---|---|---|---|---|---|", row, "", f"Overall: {'PASS' if ok else 'FAIL'}", "",
              "Reproduction by the author in a clean environment under Amendment A1; not independent validation and not production readiness."]
    out = EV / f"ic04_reproduction_{dt.date.today().isoformat()}_{a.environment}_{uuid.uuid4().hex[:8]}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
