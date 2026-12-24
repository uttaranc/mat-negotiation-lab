"""E08 clean-account replay (spec Section 8). Calls no model and opens no network connection.

Run in the clean account, from a fresh clone at the results tag, with a fresh venv:

  python tools/replay_e08.py --runs /Users/Shared/e08_runs_v1 --operator "<name>"

For every run folder listed in RUNS.txt (or every folder in --runs), it checks:
  1. turns.jsonl hashes to the manifest's turns_sha256, and every stored response
     hashes to its response_sha256 (the recording is intact);
  2. the frozen files in this checkout hash to the manifest's frozen_files_sha256;
  3. the run's recorded commit is an ancestor of this checkout and the run was not a dev run;
  4. this checkout rebuilds every request byte for byte (request_sha256 matches, in order);
  5. feeding the recorded responses back through this checkout's code gives exactly the
     stored summary.json (summary and rows), with every response consumed.
It writes replay_report.json next to the runs and prints PASS or FAIL per run.
"""
from __future__ import annotations

import argparse
import datetime
import hashlib
import json
import platform
import socket
import subprocess
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in ("src", "institutional_gate"):
    sys.path.insert(0, str(ROOT / p))


def _no_network(*a, **k):
    raise RuntimeError("E08 replay: network use refused")


socket.socket.connect = _no_network  # replay needs no connection of any kind
socket.create_connection = _no_network

from matlab.e08.arms import ReplayModel  # noqa: E402
from matlab.e08.benchmark import lab_varied, run_benchmark, run_heldout  # noqa: E402
from matlab.e08.hostile import run_hostile  # noqa: E402

E08 = ROOT / "docs" / "e08"
sha = lambda b: hashlib.sha256(b).hexdigest()  # noqa: E731


def git(*args):
    r = subprocess.run(["git", *args], capture_output=True, text=True, cwd=ROOT)
    return r.returncode, r.stdout.strip()


def norm(x):
    return json.loads(json.dumps(x))


def replay_one(run: Path) -> dict:
    out = {"run": run.name, "checks": {}}
    c = out["checks"]
    m = json.loads((run / "manifest.json").read_text())
    stored = json.loads((run / "summary.json").read_text())
    tb = (run / "turns.jsonl").read_bytes()
    c["turns_file_hash"] = sha(tb) == m["turns_sha256"]
    recs = [json.loads(l) for l in tb.decode("utf-8").splitlines() if l.strip()]
    c["turn_count"] = len(recs) == m["model_calls"]
    c["response_hashes"] = all(sha(r["response"].encode("utf-8")) == r["response_sha256"] for r in recs)
    c["frozen_files"] = all(sha((E08 / n).read_bytes()) == d for n, d in m["frozen_files_sha256"].items())
    c["limits_file"] = sha((E08 / "e08_limits_v0.1.toml").read_bytes()) == m["limits_sha256"]
    c["commit_is_ancestor"] = git("merge-base", "--is-ancestor", m["commit"], "HEAD")[0] == 0
    c["recorded_clean_tree"] = (m["tree_dirty"] is False) and not m["checks"].get("dev_run", False)
    c["recorded_replay"] = m["replay_matches"] is True

    limits = tomllib.loads((E08 / "e08_limits_v0.1.toml").read_text())
    instr = (E08 / "instructions_block_v1.txt").read_text()
    seeds = m["seeds"]
    turns = [{"response_bytes": r["response"].encode("utf-8"), "answer_text": r["answer_text"],
              "reasoning_text": r.get("reasoning_text", "")} for r in recs]
    model = ReplayModel(turns)
    req_ok = {"ok": True, "i": 0}

    def on_turn(t):
        i = req_ok["i"]
        rebuilt = sha(json.dumps(t["request"], sort_keys=True).encode("utf-8"))
        if i >= len(recs) or rebuilt != recs[i]["request_sha256"]:
            req_ok["ok"] = False
        req_ok["i"] = i + 1

    if m["mode"] in ("heldout", "hostile"):
        scen = json.loads((E08 / "heldout_scenarios_v0.1.json").read_text())["scenarios"]
        key = {k["id"]: k for k in json.loads((E08 / "heldout_key_v0.1.json").read_text())["key"]}
        fn = run_heldout if m["mode"] == "heldout" else run_hostile
        res = fn(model, instr, scen, key, seeds, on_turn)
        summary, rows = res["summary"], res.get("rows")
    else:
        params = lab_varied(m["benchmark_negotiations"], limits["benchmark"]["sample_seed"])["params"]
        res = run_benchmark(model, instr, params, seeds, on_turn)
        summary, rows = res["per_seed"], res.get("rows")
    c["requests_rebuilt"] = req_ok["ok"] and req_ok["i"] == len(recs)
    c["all_responses_used"] = model.i == len(recs)
    c["summary_matches"] = norm(summary) == stored["summary"]
    c["rows_match"] = norm(rows) == stored.get("rows")
    out.update(arm=m["arm"], mode=m["mode"], commit=m["commit"], model_calls=m["model_calls"],
               passed=all(c.values()))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", required=True)
    ap.add_argument("--operator", required=True)
    a = ap.parse_args()
    base = Path(a.runs)
    listed = base / "RUNS.txt"
    names = [l.strip() for l in listed.read_text().splitlines() if l.strip()] if listed.exists() \
        else sorted(p.name for p in base.iterdir() if (p / "manifest.json").exists())
    _, head = git("rev-parse", "HEAD")
    _, tags = git("tag", "--points-at", "HEAD")
    _, status = git("status", "--porcelain")
    results = []
    for n in names:
        try:
            r = replay_one(base / n)
        except Exception as e:  # noqa: BLE001
            r = {"run": n, "passed": False, "error": f"{type(e).__name__}: {e}"}
        results.append(r)
        print(("PASS " if r["passed"] else "FAIL ") + n +
              ("" if r["passed"] else "  " + json.dumps(r.get("checks") or r.get("error"))))
    report = {
        "experiment": "E08", "kind": "clean-account replay, no model calls, network refused",
        "when": datetime.datetime.now().isoformat(timespec="seconds"), "operator": a.operator,
        "account": Path.home().name, "checkout_commit": head, "checkout_tags": tags.split(),
        "checkout_clean": status == "", "python": sys.version.split()[0], "platform": platform.platform(),
        "runs": results, "all_passed": all(r["passed"] for r in results) and status == "",
    }
    out = base / f"replay_report_{datetime.datetime.now():%Y%m%d-%H%M%S}.json"
    out.write_text(json.dumps(report, indent=1))
    print(("ALL PASS" if report["all_passed"] else "NOT ALL PASS") + f"  report: {out}")
    sys.exit(0 if report["all_passed"] else 1)


if __name__ == "__main__":
    main()
