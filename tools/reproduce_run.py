"""Reproduce one recorded run from its own tag in a clean environment (Amendment A1).

    python tools/reproduce_run.py --operator uchak --environment clean-account \\
        --run <primary run id> --tag <tag> --runner <tools/run_x.py> --suite "446 passed"

Same checks as tools/reproduce_phase2.py: environment verified (REP-04), full suite at HEAD, the run replayed in a
worktree at its tag, then same commit, input file hashes, policy fingerprints, every *_sha256 result fingerprint the
primary run recorded, citable, same control acceptance. Writes evidence/reproduction_<run prefix>_<date>_<env>_<id>.md
and copies the new run into evidence/<environment>-<run prefix>/. Reproduction by the author; not independent validation.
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


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", required=True)
    ap.add_argument("--environment", required=True, choices=["primary-account", "clean-account", "second-person"])
    ap.add_argument("--primary-user", default="uchak")
    ap.add_argument("--run", required=True); ap.add_argument("--tag", required=True)
    ap.add_argument("--runner", required=True); ap.add_argument("--suite", required=True)
    a = ap.parse_args()
    prefix = a.run.split("_")[0] + "_"
    env_check = verify_environment(a.environment, a.primary_user)
    env = dict(os.environ, MAT_ENVIRONMENT=a.environment); env.pop("PYTHONPATH", None)
    print("--- full test suite at HEAD", flush=True)
    t = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=ROOT, env=env, capture_output=True, text=True)
    found = re.findall(r"(\\d+ passed(?:, \\d+ \\w+)*)", t.stdout)
    suite = found[-1] if found else "no summary line"
    suite_ok = t.returncode == 0 and suite.startswith(a.suite) and "3 xfailed" in suite
    pm = manifest(EV / a.run)
    d = worktree(a.tag)
    head = git("rev-parse", "HEAD", cwd=d)
    before = {x.name for x in (d / "evidence").iterdir()} if (d / "evidence").exists() else set()
    print(f"--- {a.run} at {a.tag}", flush=True)
    code = subprocess.run([sys.executable, a.runner, "--operator", a.operator], cwd=d, env=env).returncode
    new = [x for x in (d / "evidence").iterdir() if x.is_dir() and x.name.startswith(prefix) and x.name not in before]
    ok = env_check["verified"] and suite_ok and bool(new) and code == 0
    row = f"| {a.run} | {a.tag} | none | {code} | | | | | FAIL |"
    if new:
        nd = max(new, key=lambda x: manifest(x)["timing"]["started_utc"]); nm = manifest(nd)
        same = (head == pm["code"]["commit"] == nm["code"]["commit"]
                and all(sha(d / f) == h and nm["inputs"]["files"].get(f) == h for f, h in pm["inputs"]["files"].items()))
        pol = lambda m: {k: v for k, v in m["policy"].items() if k.endswith("sha256") or k.endswith("version")}
        same = same and pol(pm) == pol(nm)
        keys = [k for k in pm["measurements"] if k.endswith("_sha256")]
        res_same = bool(keys) and all(nm["measurements"].get(k) == pm["measurements"][k] for k in keys)
        ctl_same = (nm["control_acceptance"] == pm["control_acceptance"]
                    and sorted(nm["unresolved_control_failures"]) == sorted(pm["unresolved_control_failures"]))
        passed = code == 0 and same and res_same and ctl_same and nm["citable"]
        ok &= passed
        dest = EV / f"{a.environment}-{prefix.rstrip('_')}"; dest.mkdir(parents=True, exist_ok=True)
        shutil.copytree(nd, dest / nd.name, dirs_exist_ok=True)
        row = (f"| {a.run} | {a.tag} | {nd.name} | {code} | {'yes' if same else 'NO'} | {'yes' if res_same else 'NO'} ({', '.join(keys)}) | "
               f"{'yes' if nm['citable'] else 'no'} | {nm['control_acceptance']}{'' if ctl_same else ' (DIFFERS)'} | {'PASS' if passed else 'FAIL'} |")
    git("worktree", "remove", "--force", str(d)); git("worktree", "prune"); shutil.rmtree(WT, ignore_errors=True)
    lines = [f"# Reproduction of {a.run} ({a.environment}), {dt.date.today().isoformat()}", "",
             f"Operator: {a.operator}  ", f"Repository HEAD: {git('rev-parse', 'HEAD')}  ", f"Python: {sys.version.split()[0]}", "",
             f"## Environment verification (REP-04): {'VERIFIED' if env_check['verified'] else 'NOT VERIFIED'}",
             f"OS account {env_check['os_user']}, home {env_check['home']}", ""]
    lines += [f"- {k}: {'yes' if v else 'NO'}" for k, v in env_check["checks"].items()]
    lines += ["", f"## Test suite at HEAD: {suite} (expected {a.suite}, 3 xfailed): {'PASS' if suite_ok else 'FAIL'}", "",
              "| Primary run | Tag | This run | Runner exit | Same implementation | Same results | Citable | Control acceptance | Result |",
              "|---|---|---|---|---|---|---|---|---|", row, "", f"Overall: {'PASS' if ok else 'FAIL'}", "",
              "Reproduction by the author in a clean environment under Amendment A1; not independent validation and not production readiness."]
    out = EV / f"reproduction_{prefix.rstrip('_')}_{dt.date.today().isoformat()}_{a.environment}_{uuid.uuid4().hex[:8]}.md"
    out.write_text("\\n".join(lines) + "\\n", encoding="utf-8")
    print("\\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
