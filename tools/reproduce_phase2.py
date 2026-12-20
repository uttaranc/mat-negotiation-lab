"""Phase 2 reproduction: replay the ten Phase 2 recorded runs, each from its own tag (Amendment A1).

    python tools/reproduce_phase2.py --operator uchak --environment clean-account

Each primary run was recorded at its own tag, and later sprints changed shared files (release.py,
protocol.py, governed.py), so replaying from HEAD would test different code. Each run is replayed in a
separate git worktree checked out at the run's own tagged commit, with the same Python environment.

Checks for each run (as tools/reproduce_phase1.py):
  REP-01  the runner exited 0 (a nonzero exit fails the reproduction)
  REP-02  same implementation: the worktree is at the primary run's commit; every input file the primary
          manifest hashed has the same hash; same policy and release-policy fingerprints; same parameters
          (except the command line) and seeds; and the same deterministic result fingerprint
  REP-03  integrity and control acceptance reported separately; control acceptance and the list of
          unresolved control failures must match the primary run (E15 fails the same rows, never others)
  REP-04  the environment is verified, not just labeled (reproduce_phase1.verify_environment)
Also runs the full test suite once at HEAD and records its summary line.

Writes evidence/phase2_reproduction_<date>_<environment>_<id>.md and copies each new run into
evidence/<environment>-phase2/. Exits 0 only if every check passes. Reproduction by the author in a
clean environment under Amendment A1; not independent third-party validation and not production readiness.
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

EV = ROOT / "evidence"
WT = Path.home() / "mat-lab-phase2-worktrees"
EXPECTED_SUITE = "418 passed, 3 xfailed"

# label, primary run, tag, runner, evidence prefix
PRIMARY = [
    ("E06", "e06_2026-12-19_0f6c13a4", "v0.1.0-dev11-e06", "tools/run_sprint7.py", "e06_"),
    ("E11", "e11_2026-12-19_85b6d9d6", "v0.1.0-dev13-e11", "tools/run_sprint8.py", "e11_"),
    ("E12", "e12_2026-12-19_c86fbea9", "v0.1.0-dev14-e12", "tools/run_sprint9.py", "e12_"),
    ("E07", "e07_2026-12-19_1cc043b6", "v0.1.0-dev15-e07", "tools/run_sprint10.py", "e07_"),
    ("E09", "e09_2026-12-19_d5c676cb", "v0.1.0-dev16-e09", "tools/run_sprint11.py", "e09_"),
    ("E16", "e16_2026-12-19_6c6d548a", "v0.1.0-dev17-e16", "tools/run_sprint12.py", "e16_"),
    ("E15", "e15_2026-12-19_7e517253", "v0.1.0-dev18-e15", "tools/run_sprint13.py", "e15_"),
    ("E13", "e13_2026-12-19_c9ee3329", "v0.1.0-dev19-e13", "tools/run_sprint14.py", "e13_"),
    ("E14", "e14_2026-12-19_0be245b6", "v0.1.0-dev20-e14", "tools/run_sprint15.py", "e14_"),
    ("E10", "e10_2026-12-19_f94db62f", "v0.1.0-dev21-e10", "tools/run_sprint16.py", "e10_"),
]


def git(*args, cwd=ROOT):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def worktree(tag: str) -> Path:
    d = WT / tag
    if d.exists():
        git("worktree", "remove", "--force", str(d))
        shutil.rmtree(d, ignore_errors=True)
    git("worktree", "prune")
    WT.mkdir(parents=True, exist_ok=True)
    out = subprocess.run(["git", "worktree", "add", "--detach", str(d), tag], cwd=ROOT, capture_output=True, text=True)
    if out.returncode != 0:
        raise RuntimeError(f"worktree for {tag}: {out.stderr.strip()}")
    return d


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", required=True)
    ap.add_argument("--environment", required=True, choices=["primary-account", "clean-account", "second-person"])
    ap.add_argument("--primary-user", default="uchak")
    a = ap.parse_args()

    env_check = verify_environment(a.environment, a.primary_user)          # REP-04, before anything runs
    env = dict(os.environ, MAT_ENVIRONMENT=a.environment)
    env.pop("PYTHONPATH", None)
    dest = EV / f"{a.environment}-phase2"
    dest.mkdir(parents=True, exist_ok=True)

    print("--- full test suite at HEAD", flush=True)
    t = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=ROOT, env=env,
                       capture_output=True, text=True)
    m_ = re.findall(r"(\d+ passed(?:, \d+ \w+)*)", t.stdout)
    suite = m_[-1] if m_ else "no summary line"
    suite_ok = t.returncode == 0 and suite.startswith(EXPECTED_SUITE.split(",")[0]) and "3 xfailed" in suite

    ok = env_check["verified"] and suite_ok
    rows, unresolved, notes = [], [], []
    for label, pid, tag, runner, prefix in PRIMARY:
        print(f"--- {label} at {tag}", flush=True)
        pm = manifest(EV / pid)
        try:
            d = worktree(tag)
        except RuntimeError as e:
            ok = False
            rows.append(f"| {label} | {pid} | {tag} | none | worktree failed | | | | | FAIL |")
            notes.append(str(e))
            continue
        head = git("rev-parse", "HEAD", cwd=d)
        before = {x.name for x in (d / "evidence").iterdir()} if (d / "evidence").exists() else set()
        code = subprocess.run([sys.executable, runner, "--operator", a.operator], cwd=d, env=env).returncode
        new = [x for x in (d / "evidence").iterdir() if x.is_dir() and x.name.startswith(prefix) and x.name not in before]
        if not new:
            ok = False
            rows.append(f"| {label} | {pid} | {tag} | none | {code} | | | | | FAIL |")
            continue
        nd = max(new, key=lambda x: manifest(x)["timing"]["started_utc"])
        nm = manifest(nd)
        commit_same = head == pm["code"]["commit"] == nm["code"]["commit"]
        files_same = all(sha(d / f) == h and nm["inputs"]["files"].get(f) == h for f, h in pm["inputs"]["files"].items())
        pol = lambda m: {k: v for k, v in m["policy"].items() if k.endswith("sha256") or k.endswith("version")}
        policy_same = pol(pm) == pol(nm)
        strip = lambda p: {k: v for k, v in p.items() if k != "command"}
        params_same = strip(pm["inputs"]["parameters"]) == strip(nm["inputs"]["parameters"]) and pm["inputs"]["seeds"] == nm["inputs"]["seeds"]
        result_same = nm["measurements"].get("results_sha256") is not None and \
            nm["measurements"].get("results_sha256") == pm["measurements"].get("results_sha256")
        controls_same = (nm.get("control_acceptance") == pm.get("control_acceptance")
                         and sorted(nm.get("unresolved_control_failures", [])) == sorted(pm.get("unresolved_control_failures", [])))
        same = commit_same and files_same and policy_same and params_same
        passed = code == 0 and same and result_same and controls_same and nm["citable"]
        ok &= passed
        for c in nm.get("unresolved_control_failures", []):
            unresolved.append(f"{label}: {c}")
        shutil.copytree(nd, dest / nd.name, dirs_exist_ok=True)
        rows.append(f"| {label} | {pid} | {tag} | {nd.name} | {code} | {'yes' if same else 'NO'} | "
                    f"{'yes' if result_same else 'NO'} | {'yes' if nm['citable'] else 'no: ' + '; '.join(nm['not_citable_because'])} | "
                    f"{nm.get('control_acceptance', 'n/a')}{'' if controls_same else ' (DIFFERS from primary)'} | {'PASS' if passed else 'FAIL'} |")
        git("worktree", "remove", "--force", str(d))
    git("worktree", "prune")
    shutil.rmtree(WT, ignore_errors=True)

    lines = [f"# Phase 2 reproduction ({a.environment}), {dt.date.today().isoformat()}", "",
             f"Operator: {a.operator}  ", f"Repository HEAD: {git('rev-parse', 'HEAD')}  ", f"Python: {sys.version.split()[0]}", "",
             f"## Environment verification (REP-04): {'VERIFIED' if env_check['verified'] else 'NOT VERIFIED'}",
             f"OS account {env_check['os_user']} (effective uid), home {env_check['home']}; "
             f"environment variables said {env_check['env_user']}", ""]
    lines += [f"- {k}: {'yes' if v else 'NO'}" for k, v in env_check["checks"].items()]
    lines += ["", f"## Test suite at HEAD: {suite} (expected {EXPECTED_SUITE}): {'PASS' if suite_ok else 'FAIL'}", "",
              "## Runs, each replayed in a worktree at its own tag", "",
              "| Experiment | Primary run | Tag | This run | Runner exit | Same implementation | Same result | Citable | Control acceptance | Result |",
              "|---|---|---|---|---|---|---|---|---|---|", *rows, ""]
    if notes:
        lines += ["Notes:", *[f"- {n}" for n in notes], ""]
    lines += ["## Unresolved control failures (citable evidence that the control fails; not passes)", ""]
    lines += [f"- {u}" for u in unresolved] or ["- none"]
    lines += ["", f"Overall: {'PASS' if ok else 'FAIL'}", "",
              "Wall-clock timings are measured in each environment, not compared (EC-04). Reproduction by the author in a",
              "clean environment under Amendment A1; not independent third-party validation and not production readiness.",
              "Differences are findings, not reasons to rerun."]
    out = EV / f"phase2_reproduction_{dt.date.today().isoformat()}_{a.environment}_{uuid.uuid4().hex[:8]}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
