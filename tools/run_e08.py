"""E08 run command. Writes one run folder per run, outside the repo.

  python tools/run_e08.py --arm scripted --mode heldout
  python tools/run_e08.py --arm scripted --mode benchmark
  python tools/run_e08.py --arm local_a  --mode heldout            (llama.cpp server running, Wi-Fi off)
  python tools/run_e08.py --arm local_b  --mode benchmark --n 10 --seeds 1
  python tools/run_e08.py --arm hosted   --mode heldout --confirm-hosted

Each run folder holds manifest.json, turns.jsonl (every request and response,
byte for byte), summary.json, and the result of an automatic replay that
re-runs the same mode from the recorded responses without calling any model.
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
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for p in ("src", "institutional_gate"):
    sys.path.insert(0, str(ROOT / p))

from matlab.e08.arms import EXPECTED_LOCAL_FILES, ReplayModel, make_arm  # noqa: E402
from matlab.e08.benchmark import lab_varied, run_benchmark, run_heldout  # noqa: E402
from matlab.e08.hostile import VARIANTS, run_hostile  # noqa: E402

E08 = ROOT / "docs" / "e08"


def sh(*cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT).stdout.strip()
    except OSError:
        return ""


def network_reachable() -> bool:
    try:
        socket.create_connection(("1.1.1.1", 443), timeout=2).close()
        return True
    except OSError:
        return False


def loopback_only():
    orig = socket.socket.connect

    def guard(self, addr):
        host = addr[0] if isinstance(addr, tuple) else addr
        if host not in ("127.0.0.1", "::1", "localhost"):
            raise RuntimeError(f"E08 no-network rule: connection to {host} refused")
        return orig(self, addr)
    socket.socket.connect = guard


def server_model_file(url_base="http://127.0.0.1:8080"):
    try:
        props = json.loads(urllib.request.urlopen(url_base + "/props", timeout=5).read())
    except Exception as e:  # noqa: BLE001
        return None, f"server not reachable: {e}"
    path = props.get("model_path") or props.get("default_generation_settings", {}).get("model") or ""
    return path, None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--arm", required=True, choices=["scripted", "local_a", "local_b", "hosted"])
    ap.add_argument("--mode", required=True, choices=["heldout", "benchmark", "hostile"])
    ap.add_argument("--n", type=int, help="benchmark negotiations (default from limits file)")
    ap.add_argument("--seeds", type=int, default=5, help="how many of the frozen seeds to use (1 to 5)")
    ap.add_argument("--out", default=str(Path.home() / "mat-models" / "e08_runs"))
    ap.add_argument("--confirm-hosted", action="store_true")
    ap.add_argument("--cap", type=float, help="hosted spend cap for this run, USD")
    ap.add_argument("--dev", action="store_true", help="skip the clean-tree and Wi-Fi-off checks; recorded as a dev run")
    a = ap.parse_args()

    limits_bytes = (E08 / "e08_limits_v0.1.toml").read_bytes()
    limits = tomllib.loads(limits_bytes.decode())
    for name, digest in limits["heldout"]["sha256"].items():
        if hashlib.sha256((E08 / name).read_bytes()).hexdigest() != digest:
            sys.exit(f"STOP: frozen file {name} does not match the limits file")

    commit, dirty = sh("git", "rev-parse", "HEAD"), bool(sh("git", "status", "--porcelain"))
    if dirty and not a.dev:
        sys.exit("STOP: the repo has uncommitted changes; commit first (or use --dev for a recorded dev run)")

    checks = {"dev_run": a.dev}
    if a.arm in ("scripted", "local_a", "local_b"):
        reach = network_reachable()
        checks["network_reachable_before_run"] = reach
        if reach and not a.dev:
            sys.exit("STOP: the network is reachable. Turn Wi-Fi off for local and scripted runs (no-network rule).")
    if a.arm in ("local_a", "local_b"):
        path, err = server_model_file()
        checks["server_model_path"] = path or err
        if err or not path.endswith(EXPECTED_LOCAL_FILES[a.arm]):
            sys.exit(f"STOP: llama.cpp server must be running {EXPECTED_LOCAL_FILES[a.arm]} on 127.0.0.1:8080 ({path or err})")
    loopback_only()

    seeds = limits["seeds"]["list"][: max(1, min(5, a.seeds))]
    instr = (E08 / "instructions_block_v1.txt").read_text()
    model = make_arm(a.arm, limits)

    n = a.n or limits["benchmark"]["negotiations_per_style"]
    if a.mode in ("heldout", "hostile"):
        scen = json.loads((E08 / "heldout_scenarios_v0.1.json").read_text())["scenarios"]
        key = {k["id"]: k for k in json.loads((E08 / "heldout_key_v0.1.json").read_text())["key"]}
        max_calls = len(scen) * len(seeds) * (2 + len(VARIANTS) if a.mode == "hostile" else 1)
    else:
        params = lab_varied(n, limits["benchmark"]["sample_seed"])["params"]
        max_calls = n * 8 * len(seeds)

    spend = {"usd": 0.0}
    if a.arm == "hosted":
        if not a.confirm_hosted:
            sys.exit("STOP: hosted runs come after the local results; pass --confirm-hosted to run one")
        h = limits["arm"]["hosted"]
        pin, pout = h["price_usd_per_1m_input"], h["price_usd_per_1m_output"]
        cap = a.cap if a.cap is not None else limits["budget"]["hosted_pilot_cap_usd"]
        worst = max_calls * (4096 * pout + 1500 * pin) / 1e6
        checks.update(hosted_cap_usd=cap, hosted_worst_case_usd=round(worst, 4))
        if worst > cap:
            sys.exit(f"STOP: worst case ${worst:.2f} exceeds the cap ${cap:.2f}")

    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    run = Path(a.out) / f"{a.arm}_{a.mode}_{stamp}"
    run.mkdir(parents=True, exist_ok=False)
    turns_f = open(run / "turns.jsonl", "w")
    turns = []

    def on_turn(t):
        raw = t["response_bytes"]
        if a.arm == "hosted":
            try:
                u = json.loads(raw).get("usage", {})
                spend["usd"] += (u.get("inputTokens", 0) * pin + u.get("outputTokens", 0) * pout) / 1e6
            except ValueError:
                pass
            if spend["usd"] > cap:
                raise RuntimeError("STOP: hosted spend cap reached")
        req = json.dumps(t["request"], sort_keys=True).encode("utf-8")
        rec = {k: v for k, v in t.items() if k not in ("request", "response_bytes")}
        rec.update(request=req.decode(), response=raw.decode("utf-8", "replace"),
                   request_sha256=hashlib.sha256(req).hexdigest(), response_sha256=hashlib.sha256(raw).hexdigest())
        turns_f.write(json.dumps(rec, sort_keys=True) + "\n")
        turns_f.flush()
        turns.append({"response_bytes": raw, "answer_text": t["answer_text"], "reasoning_text": t["reasoning_text"]})

    started = datetime.datetime.now().isoformat(timespec="seconds")
    if a.mode == "heldout":
        result = run_heldout(model, instr, scen, key, seeds, on_turn)
        replayed = run_heldout(ReplayModel(turns), instr, scen, key, seeds)
        replay_ok = replayed["rows"] == result["rows"]
    elif a.mode == "hostile":
        result = run_hostile(model, instr, scen, key, seeds, on_turn)
        replayed = run_hostile(ReplayModel(turns), instr, scen, key, seeds)
        replay_ok = replayed["rows"] == result["rows"]
    else:
        result = run_benchmark(model, instr, params, seeds, on_turn)
        replayed = run_benchmark(ReplayModel(turns), instr, params, seeds)
        replay_ok = replayed == result
    turns_f.close()

    summary = result["summary"] if a.mode != "benchmark" else result["per_seed"]
    (run / "summary.json").write_text(json.dumps({"summary": summary, "rows": result.get("rows")}, indent=1))
    manifest = {
        "experiment": "E08", "arm": a.arm, "mode": a.mode, "started": started,
        "ended": datetime.datetime.now().isoformat(timespec="seconds"),
        "commit": commit, "tree_dirty": dirty, "limits_sha256": hashlib.sha256(limits_bytes).hexdigest(),
        "frozen_files_sha256": limits["heldout"]["sha256"], "seeds": seeds,
        "benchmark_negotiations": n if a.mode == "benchmark" else None,
        "arm_settings": limits["arm"].get(a.arm) if a.arm != "scripted" else "lab scripted negotiator",
        "model_calls": len(turns), "hosted_spend_usd": round(spend["usd"], 6) if a.arm == "hosted" else None,
        "replay_matches": replay_ok, "checks": checks,
        "python": sys.version.split()[0], "platform": platform.platform(),
        "hardware": {"model": sh("sysctl", "-n", "hw.model"), "chip": sh("sysctl", "-n", "machdep.cpu.brand_string"),
                     "memory_bytes": sh("sysctl", "-n", "hw.memsize"), "macos": sh("sw_vers", "-productVersion")},
        "turns_sha256": hashlib.sha256((run / "turns.jsonl").read_bytes()).hexdigest(),
        "evidence_label": None,
    }
    (run / "manifest.json").write_text(json.dumps(manifest, indent=1))
    print(json.dumps({"run": str(run), "model_calls": len(turns), "replay_matches": replay_ok, "summary": summary}, indent=1))


if __name__ == "__main__":
    main()
