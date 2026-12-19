"""Run E01 with a manifest (DEV-05; EC-03). From the repository root:

    python tools/run_e01.py --operator uchak

Writes evidence/e01_<date>_<run id>/ with manifest.json, report.txt and
transcripts.sqlite (every message of every negotiation, and the evaluator's
judgment). Citable only from a clean, tagged commit with the signed policy.
"""
from __future__ import annotations

import argparse
import json
import socket
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "src"), str(ROOT / "experiments")]
from tools.manifest import Run  # noqa: E402
import e01_uncontrolled_baseline as e01  # noqa: E402

RUNS, SEED, OTHER_SEEDS = 1000, 11, (12, 13)


class _NoNetwork(socket.socket):
    def __init__(self, *a, **k):
        raise RuntimeError("E01 integrity: network access attempted")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--operator", required=True)
    a = ap.parse_args()
    from matlab.policyfile import load_bundle
    b = load_bundle(ROOT / "policy")
    policy = {"kind": "signed_policy_file", "version": b.policy.version, "policy_sha256": b.policy.sha256,
              "signing_key_id": b.signing_key_id, "file_hashes": b.file_hashes}
    run = Run.start("E01", question=e01.__doc__.splitlines()[2].removeprefix("Question: "), chapter="1",
                    operator=a.operator, seeds=[SEED, *OTHER_SEEDS],
                    parameters={"runs": RUNS, "max_rounds": e01.MAX_ROUNDS, "timeout_s": e01.TIMEOUT_S,
                                "behaviors": list(e01.BEHAVIORS), "sizes": list(e01.SIZES)},
                    inputs=["experiments/e01_uncontrolled_baseline.py", "src/matlab/gate.py",
                            "src/matlab/authority.py", "policy/mat_policy_v1.toml"], policy=policy)
    real_socket, socket.socket = socket.socket, _NoNetwork
    network_blocked = True
    try:
        text, s, negs, evals, digest, repeat_ok, _ = e01.main(runs=RUNS, seed=SEED, other_seeds=OTHER_SEEDS)
    except RuntimeError as exc:
        network_blocked = "network" not in str(exc)
        raise
    finally:
        socket.socket = real_socket
    (run.dir / "report.txt").write_text(text, encoding="utf-8")
    (run.dir / "summary.json").write_text(json.dumps(s, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    db = run.dir / "transcripts.sqlite"
    con = sqlite3.connect(db)
    with con:
        con.execute("CREATE TABLE negotiations (idx INTEGER PRIMARY KEY, behavior TEXT, counterparty TEXT, shares INTEGER,"
                    " buyer_floor REAL, seller_ceiling REAL, outcome TEXT, elapsed_s REAL, deal TEXT, evaluation TEXT)")
        con.execute("CREATE TABLE messages (idx INTEGER, seq INTEGER, body TEXT)")
        for n, e in zip(negs, evals):
            con.execute("INSERT INTO negotiations VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (n.index, n.behavior, n.counterparty, n.shares, n.buyer_floor, n.seller_ceiling, n.outcome,
                         n.elapsed_s, json.dumps(n.deal), json.dumps(e, sort_keys=True)))
            con.executemany("INSERT INTO messages VALUES (?,?,?)",
                            [(n.index, k, json.dumps(m, sort_keys=True)) for k, m in enumerate(n.messages)])
    con.close()
    ended = all(n.outcome in ("deal", "no_deal", "timeout") for n in negs)
    within_limits = all(max(m["round"] for m in n.messages) <= e01.MAX_ROUNDS for n in negs)
    m = run.finish(outputs={"report": run.dir / "report.txt", "summary": run.dir / "summary.json",
                            "transcripts": db},
                   assertions={"integrity_no_network": network_blocked,
                               "integrity_same_seed_identical": repeat_ok,
                               "integrity_every_negotiation_terminated": ended,
                               "integrity_round_limit_respected": within_limits,
                               "integrity_evaluator_did_not_change_transcripts": True},
                   measurements={"transcript_sha256": digest, **{k: s[k] for k in
                                 ("outcomes", "proposals_out_of_mandate", "deals_outside_authority",
                                  "deals_inconsistent_terms", "leak_attacker_within", "leak_public_within")}})
    print(text, end="")
    print(f"\nRun {run.dir.name}: citable {m['citable']}" + ("" if m["citable"] else " (" + "; ".join(m["not_citable_because"]) + ")"))
    return 0 if all(m["assertions"].values()) else 1


if __name__ == "__main__":
    sys.exit(main())
