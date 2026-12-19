"""Sprint 1 reproduction (DEV-03, G02), with a manifest for every run (EC-03).

From the repository root, in a fresh virtual environment:

    python tools/reproduce_sprint1.py --operator <your name> --environment <primary-account|clean-account>

Steps, each recorded as its own run under evidence/:
  1. Frozen baseline unchanged (hashes in baseline/BASELINE.json)
  2. The 35 baseline tests
  3. README demo: PASS at 222,410.96 and FAIL at 78,410.96
  4. E03, E04 (seed 11) and E05 against the December 17, 2026 records
  5. Parity: the 35 tests and the experiment outputs under the modular package
  6. The full test suite

Writes evidence/sprint1_reproduction_<date>_<operator>.md and exits 0 only if
every check passes. Run it from the tagged commit in your primary account and
again in a fresh macOS user account (Amendment A1, docs/clean_account_reproduction.md).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.manifest import Run, sha256_file  # noqa: E402

EXPERIMENTS = [
    ("E03", "e03_history_dependent_valuation", "Do identical terms get different verdicts when only history differs?", "4", []),
    ("E04", "e04_floor_mapping_leakage", "Can a counterparty map the floor from three bids? (run 1 reproduction)", "5", [11]),
    ("E05", "e05_cross_session_budgets", "Do new sessions or affiliates reset the rejection count?", "4", []),
]


def _env() -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(ROOT / "institutional_gate"), str(ROOT / "src"), str(ROOT)])
    env["PYTHONHASHSEED"] = "0"
    return env


def _sh(cmd, out_file: Path) -> int:
    proc = subprocess.run(cmd, cwd=ROOT, env=_env(), capture_output=True, text=True)
    out_file.write_text(proc.stdout + ("\n--- stderr ---\n" + proc.stderr if proc.stderr else ""), encoding="utf-8")
    return proc.returncode


def _junit(path: Path) -> dict:
    root = ET.parse(path).getroot()
    suite = root if root.tag == "testsuite" else root.find("testsuite")
    return {k: int(suite.get(k, 0)) for k in ("tests", "failures", "errors", "skipped")}


def _rules() -> dict:
    sys.path.insert(0, str(ROOT / "institutional_gate"))
    import negotiation_gate as g
    gate = g.build_demo()[0]
    return {"kind": "baseline_ruleset", "version": gate.rules.version, "rules_sha256": gate.rules_hash,
            "note": "Code-default RuleSet, signed in-process by build_demo; replaced by the signed policy file in DEV-04"}


def _pytest(name, question, operator, policy, paths, expect_tests=None):
    run = Run.start(name, question=question, chapter="7", run_class="baseline_reproduction",
                    operator=operator, inputs=[p for p in paths if p.endswith(".py")], policy=policy)
    xml, log = run.dir / "junit.xml", run.dir / "pytest.txt"
    code = _sh([sys.executable, "-m", "pytest", *paths, "-q", "-p", "no:cacheprovider", f"--junitxml={xml}"], log)
    counts = _junit(xml) if xml.exists() else {"tests": 0, "failures": 0, "errors": 1, "skipped": 0}
    ok = {"exit_code_zero": code == 0, "no_failures": counts["failures"] == 0 and counts["errors"] == 0,
          "none_skipped": counts["skipped"] == 0}
    if expect_tests is not None:
        ok[f"exactly_{expect_tests}_tests"] = counts["tests"] == expect_tests
    run.finish(outputs={"junit": xml, "log": log}, assertions=ok, measurements=counts)
    return run, counts


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", required=True, help="who is running this")
    ap.add_argument("--environment", required=True, choices=["primary-account", "clean-account", "second-person"],
                    help="primary-account: your usual login; clean-account: a fresh macOS user (Amendment A1); second-person: optional, G07")
    a = ap.parse_args()
    policy = _rules()
    policy["environment"] = a.environment
    results = []

    # 1 frozen baseline
    base = json.loads((ROOT / "baseline" / "BASELINE.json").read_text(encoding="utf-8"))
    run = Run.start("BASELINE", question="Is the frozen baseline unchanged?", chapter="-",
                    run_class="baseline_reproduction", operator=a.operator, policy=policy)
    checks = {e["frozen_copy"]: sha256_file(ROOT / e["frozen_copy"]) == e["sha256"] == sha256_file(ROOT / e["original"])
              for e in base["files"]}
    run.finish(assertions=checks, measurements={"files": len(checks)})
    results.append(("Frozen baseline unchanged", run))

    # 2 the 35 baseline tests
    run, c = _pytest("TESTS35", "Do the 35 reported baseline tests pass?", a.operator, policy,
                     ["tests/test_negotiation_gate.py"], expect_tests=35)
    results.append((f"Baseline tests: {c['tests']} run, {c['failures']} failures, {c['errors']} errors", run))

    # 3 demo
    run = Run.start("DEMO", question="Does the README demo give the recorded values?", chapter="4",
                    run_class="baseline_reproduction", operator=a.operator, policy=policy,
                    inputs=["institutional_gate/negotiation_gate.py"])
    out = run.dir / "stdout.txt"
    code = _sh([sys.executable, "institutional_gate/negotiation_gate.py"], out)
    text = out.read_text(encoding="utf-8")
    run.finish(outputs={"stdout": out}, assertions={
        "exit_code_zero": code == 0,
        "pass_at_222410.96": "HL-SOLE PASS pass 222410.96" in text,
        "fail_at_78410.96": "HL-SHOPPED FAIL score_below_minimum 78410.96" in text,
        "audit_chain_verifies": "Audit chain verifies: True" in text})
    results.append(("README demo", run))

    # 4 experiments
    for exp, stem, question, chapter, seeds in EXPERIMENTS:
        run = Run.start(exp, question=question, chapter=chapter, run_class="baseline_reproduction",
                        operator=a.operator, seeds=seeds, policy=policy,
                        inputs=[f"experiments/{stem}.py", f"research_results/{stem}_2026-12-17.txt"])
        out = run.dir / "stdout.txt"
        code = _sh([sys.executable, f"experiments/{stem}.py"], out)
        recorded = (ROOT / "research_results" / f"{stem}_2026-12-17.txt").read_text(encoding="utf-8")
        got = out.read_text(encoding="utf-8")
        run.finish(outputs={"stdout": out}, assertions={"exit_code_zero": code == 0,
                                                        "identical_to_dec17_record": got.strip() == recorded.strip()})
        results.append((f"{exp} matches the December 17 record", run))

    # 5 parity
    run, c = _pytest("PARITY", "Does the modular package behave exactly like the baseline?", a.operator, policy,
                     ["tests/test_parity_baseline_suite.py", "tests/test_parity_outputs.py"])
    results.append((f"Parity: {c['tests']} run, {c['failures']} failures, {c['errors']} errors", run))

    # 6 full suite
    run, c = _pytest("SUITE", "Does the full test suite pass?", a.operator, policy, ["tests"])
    results.append((f"Full suite: {c['tests']} run, {c['failures']} failures, {c['errors']} errors", run))

    allok = all(all(r.manifest["assertions"].values()) for _, r in results)
    day = dt.date.today().isoformat()
    lines = [f"# Sprint 1 reproduction, {day}", "",
             f"Operator: {a.operator}  ", f"Environment: {a.environment}  ", f"Commit: {results[0][1].manifest['code']['commit']}  ",
             f"Tags: {', '.join(results[0][1].manifest['code']['tags']) or 'none'}  ",
             f"Working tree clean: {results[0][1].manifest['code']['dirty'] is False}  ",
             f"Python: {results[0][1].manifest['environment']['python']} on {results[0][1].manifest['environment']['os']}", "",
             "| Check | Result | Run | Citable |", "|---|---|---|---|"]
    for label, r in results:
        res = "PASS" if all(r.manifest["assertions"].values()) else "FAIL"
        cit = "yes" if r.manifest["citable"] else "no: " + "; ".join(r.manifest["not_citable_because"])
        lines.append(f"| {label} | {res} | {r.dir.name} | {cit} |")
    lines += ["", f"Overall: {'PASS' if allok else 'FAIL'}", "",
              "G02 (Amendment A1) needs two reports from the same tag: primary-account and clean-account.",
              "Differences are findings, not reasons to rerun."]
    # F-S1-02: the first run ID makes every report name unique, so no report is overwritten.
    first_id = results[0][1].manifest["identity"]["run_id"]
    report = ROOT / "evidence" / f"sprint1_reproduction_{day}_{a.operator}_{a.environment}_{first_id}.md"
    report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0 if allok else 1


if __name__ == "__main__":
    sys.exit(main())
