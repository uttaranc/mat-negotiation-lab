"""D5: reproduce the six Phase 1 recorded runs and compare them with the
primary-account runs (Amendment A1; Phase 1 reconciliation D5).

    python tools/reproduce_phase1.py --operator uchak --environment clean-account

For each experiment it runs the experiment's own runner (each writes its own
manifest) and checks:

  REP-01  every runner exited 0; a nonzero exit is recorded and fails the whole
          reproduction, it is never just a warning
  REP-02  the implementation is the same as the primary run's: every input file
          the primary manifest hashed has the same hash now; no file under src/,
          experiments/ or policy/ that existed at the primary commit has changed
          (git diff, added files excluded); same policy fingerprint, parameters
          (except the command line) and seeds
          plus the deterministic result fingerprint equals the primary run's
  REP-03  integrity and control acceptance are reported separately: a run whose
          controls fail is still citable evidence, and its failures are listed
  REP-04  the environment is verified, not just labeled (see verify_environment)

Lab latency (E04) is measured, not compared (EC-04). Writes
evidence/phase1_reproduction_<date>_<environment>_<id>.md and exits 0 only if
every check passes. Author reproduction in a clean environment establishes
reproducibility under the agreed protocol; it is not independent third-party
validation and not production readiness.
"""
from __future__ import annotations

import argparse
import datetime as dt
import getpass
import hashlib
import json
import os
import subprocess
import sys
import uuid
from importlib import metadata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EV = ROOT / "evidence"
IMPLEMENTATION_PATHS = ("src", "experiments", "policy")
ALLOWED_DISTRIBUTIONS = {"cryptography", "cffi", "pycparser", "pytest", "iniconfig", "packaging", "pluggy",
                         "pygments", "pip", "setuptools", "wheel"}

# label, primary run, evidence prefix, runner, result-fingerprint key
PRIMARY = [
    ("E01", "e01_2026-12-19_3d14ebc9", "e01_", "tools/run_e01.py", "transcript_sha256"),
    ("E02", "e02_2026-12-19_f85716a1", "e02_", "tools/run_sprint4.py", "results_sha256"),
    ("E03 grid", "e03g_2026-12-19_21682a2f", "e03g_", "tools/run_sprint4.py", "results_sha256"),
    ("E04 extension", "e04x_2026-12-19_bab29f06", "e04x_", "tools/run_sprint5.py", "results_sha256"),
    ("E05 under policy", "e05p_2026-12-19_347456d7", "e05p_", "tools/run_sprint5.py", "outputs.results"),
    ("E04-03 run 2", "e04-03r2_2026-12-19_97898ae1", "e04-03r2_", "tools/run_e04_03_run2.py", "results_sha256"),
]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def git(*args):
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else None


def manifest(run_dir: Path) -> dict:
    return json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))


def fingerprint(m: dict, key: str):
    if key == "outputs.results":
        return m.get("outputs", {}).get("results", {}).get("sha256")
    return m.get("measurements", {}).get(key)


def newest(prefix: str, before: set):
    c = [d for d in EV.iterdir() if d.is_dir() and d.name.startswith(prefix) and d.name not in before]
    return max(c, key=lambda d: manifest(d)["timing"]["started_utc"]) if c else None


def verify_environment(kind: str, primary_user: str) -> dict:
    """REP-04: check the actual account and environment against the agreed
    clean-environment requirements (docs/clean_account_reproduction.md)."""
    # F-P1-01: read the account from the operating system, not from USER/LOGNAME/HOME,
    # which can survive `su` and made the first clean-account report say NOT VERIFIED.
    import pwd
    acct = pwd.getpwuid(os.geteuid())
    user, home = acct.pw_name, Path(acct.pw_dir).resolve()
    env_user = getpass.getuser()
    checks = {"os_user_is_" + ("the primary user" if kind == "primary-account" else "not the primary user"):
              (user == primary_user) if kind == "primary-account" else (user != primary_user)}
    if kind != "primary-account":
        origin = git("config", "--get", "remote.origin.url") or ""
        porcelain = git("status", "--porcelain", "--", ".", ":(exclude)evidence")
        dists = {(d.metadata["Name"] or "").lower() for d in metadata.distributions()}
        checks.update({
            "repository_inside_this_users_home": ROOT.resolve().is_relative_to(home),
            "fresh_clone_from_shared_git_bundle": origin.startswith("/Users/Shared/") and origin.endswith(".bundle"),
            "virtual_environment_inside_repository": sys.prefix != sys.base_prefix
                                                     and Path(sys.prefix).resolve().is_relative_to(ROOT.resolve()),
            "no_inherited_PYTHONPATH": not os.environ.get("PYTHONPATH"),
            "only_required_packages_installed": dists <= ALLOWED_DISTRIBUTIONS,
            "no_policy_signing_keys_in_this_account": not (home / ".mat-lab-keys").exists(),
            "working_tree_clean": porcelain == "",
        })
    checks["home_directory_owned_by_this_account"] = home.stat().st_uid == os.geteuid()
    return {"os_user": user, "home": str(home), "env_user": env_user, "checks": checks, "verified": all(checks.values())}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", required=True)
    ap.add_argument("--environment", required=True, choices=["primary-account", "clean-account", "second-person"])
    ap.add_argument("--primary-user", default="uchak", help="macOS user of the primary account")
    a = ap.parse_args()

    env_check = verify_environment(a.environment, a.primary_user)          # REP-04, before anything runs
    before = {d.name for d in EV.iterdir()}
    env = dict(os.environ, MAT_ENVIRONMENT=a.environment)
    exits = {}
    for runner in dict.fromkeys(p[3] for p in PRIMARY):                     # REP-01
        print(f"--- {runner}", flush=True)
        exits[runner] = subprocess.run([sys.executable, runner, "--operator", a.operator], cwd=ROOT, env=env).returncode

    head = git("rev-parse", "HEAD")
    rows, failures, unresolved, ok = [], [], [], env_check["verified"] and all(c == 0 for c in exits.values())
    for label, pid, prefix, runner, key in PRIMARY:
        pm, new = manifest(EV / pid), newest(prefix, before)
        if new is None:
            ok = False
            rows.append(f"| {label} | {pid} | none | runner exit {exits[runner]} | | | | FAIL |")
            continue
        nm = manifest(new)
        # REP-02: implementation identity
        files_same = all(sha(ROOT / f) == h and nm["inputs"]["files"].get(f) == h for f, h in pm["inputs"]["files"].items())
        changed = git("diff", "--name-only", "--diff-filter=MDRT", pm["code"]["commit"], "HEAD", "--", *IMPLEMENTATION_PATHS)
        tree_same = changed == ""
        policy_same = pm["policy"].get("policy_sha256") == nm["policy"].get("policy_sha256")
        strip = lambda p: {k: v for k, v in p.items() if k != "command"}
        params_same = strip(pm["inputs"]["parameters"]) == strip(nm["inputs"]["parameters"]) and pm["inputs"]["seeds"] == nm["inputs"]["seeds"]
        result_same = fingerprint(nm, key) is not None and fingerprint(pm, key) == fingerprint(nm, key)
        same = files_same and tree_same and policy_same and params_same
        passed = exits[runner] == 0 and same and result_same and nm["citable"]
        ok &= passed
        if not tree_same:
            failures.append(f"{label}: implementation files changed since {pm['code']['commit'][:7]}: {changed or 'git unavailable'}")
        for c in nm.get("unresolved_control_failures", []):
            unresolved.append(f"{label}: {c}")
        rows.append(f"| {label} | {pid} | {new.name} | {exits[runner]} | {'yes' if same else 'NO'} | "
                    f"{'yes' if result_same else 'NO'} | {'yes' if nm['citable'] else 'no: ' + '; '.join(nm['not_citable_because'])} | "
                    f"{nm.get('control_acceptance', 'n/a')} | {'PASS' if passed else 'FAIL'} |")

    lines = [f"# Phase 1 reproduction ({a.environment}), {dt.date.today().isoformat()}", "",
             f"Operator: {a.operator}  ", f"Commit: {head}  ", f"Tags: {git('tag', '--points-at', 'HEAD') or 'none'}  ",
             f"Python: {sys.version.split()[0]}", "",
             f"## Environment verification (REP-04): {'VERIFIED' if env_check['verified'] else 'NOT VERIFIED'}",
             f"OS account {env_check['os_user']} (effective uid), home {env_check['home']}; "
             f"environment variables said {env_check['env_user']}", ""]
    lines += [f"- {k}: {'yes' if v else 'NO'}" for k, v in env_check["checks"].items()]
    lines += ["", "## Runs", "",
              "| Experiment | Primary run | This run | Runner exit | Same implementation | Same result | Citable | Control acceptance | Result |",
              "|---|---|---|---|---|---|---|---|---|", *rows, ""]
    if failures:
        lines += ["Implementation differences:", *[f"- {f}" for f in failures], ""]
    lines += ["## Unresolved control failures (citable evidence that the control fails; not passes)", ""]
    lines += [f"- {u}" for u in unresolved] or ["- none"]
    lines += ["", f"Overall: {'PASS' if ok else 'FAIL'}", "",
              "Lab latency (E04) is measured in each environment, not compared. Reproduction by the author in a clean",
              "environment under Amendment A1; not independent third-party validation and not production readiness.",
              "Differences are findings, not reasons to rerun."]
    out = EV / f"phase1_reproduction_{dt.date.today().isoformat()}_{a.environment}_{uuid.uuid4().hex[:8]}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
