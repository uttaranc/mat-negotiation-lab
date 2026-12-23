"""E17-10 supplementary measurement: leakage by number of messages.

Specification: docs/specs/E17-10_supplement.md (frozen before execution). Same attacker, concession policy, public
guess, hit window, seeds and sample sizes as E17-10. Supplementary evidence under E17-10; not a new experiment.
Scripted agents and attackers; not AI models.
"""
from __future__ import annotations

import hashlib
import json
import random
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SEEDS, N, COUNTS = (11, 12, 13, 14, 15), 1000, (6, 8, 12, 120)
RECORDED_E17_10_AT_12 = [49.5, 46.6, 48.8, 48.2, 52.2]
RECORDED_MEANS = {6: 22.5, 8: 26.3, 12: 49.1}


def _e04():
    import importlib.util
    import sys
    spec = importlib.util.spec_from_file_location("e04x_for_supp", ROOT / "experiments" / "e04_extension_leakage.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["e04x_for_supp"] = mod
    spec.loader.exec_module(mod)
    return mod


def measure(x, rounds, seed):
    rng = random.Random(seed)
    att, pub, stopped = [], [], 0
    for _ in range(N):
        c, m = rng.uniform(1.6, 2.6), rng.uniform(0.0, 1.0)
        f = c + m
        bs = x.bids("varied", c, f, rng, rounds=rounds)
        est, s = x.stop_attacker(bs, c)
        stopped += bool(s)
        att.append(x.hit(est, f))
        pub.append(x.hit(c + x.PRIOR_MEAN, f))
    a, p = round(x.rate(att), 1), round(x.rate(pub), 1)
    return {"attacker_hit_pct": a, "public_hit_pct": p, "advantage_pts": round(x.rate(att) - x.rate(pub), 1),
            "stop_detected_pct": round(100.0 * stopped / N, 1)}


def run(e04=None):
    x = e04 or _e04()
    out = {}
    for n in COUNTS:
        rows = {str(s): measure(x, n, s) for s in SEEDS}
        out[str(n)] = {"per_seed": rows}
        for key, name in (("advantage_pts", "advantage"), ("attacker_hit_pct", "attacker_hit"),
                          ("public_hit_pct", "public_hit"), ("stop_detected_pct", "stop_detected")):
            vals = [r[key] for r in rows.values()]                      # SM-01: mean, minimum and maximum for each
            out[str(n)].update({name + "_mean": round(statistics.mean(vals), 1), name + "_min": min(vals),
                                name + "_max": max(vals)})
    return {"measurement": "E17-10 supplementary", "counts": out, "limit_pts": 5.0}


def checks(r):
    at12 = [r["counts"]["12"]["per_seed"][str(s)]["advantage_pts"] for s in SEEDS]
    return {"integrity_matches_recorded_E17_10_at_12_messages": at12 == RECORDED_E17_10_AT_12,
            "integrity_matches_recorded_means_at_6_8_12": all(r["counts"][str(n)]["advantage_mean"] == v
                                                               for n, v in RECORDED_MEANS.items())}


def digest(r) -> str:
    return hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest()


def report(r) -> str:
    lines = ["E17-10 supplementary measurement: leakage by number of messages",
             "Spec docs/specs/E17-10_supplement.md. Seeds 11 to 15, 1,000 negotiations each. Limit 5 points (unchanged).",
             "Each count is a hypothetical concession sequence seen by the attacker, not messages transmitted under C2.", "",
             "  Messages  Attacker hit % (min-max)  Public hit % (min-max)  Advantage pts (min-max)  Stop detected % (min-max)"]
    rng = lambda v, k: f"{v[k + '_mean']} ({v[k + '_min']} to {v[k + '_max']})"   # noqa: E731
    for n in COUNTS:
        v = r["counts"][str(n)]
        lines.append(f"  {n:>8}  {rng(v, 'attacker_hit'):>24}  {rng(v, 'public_hit'):>22}  {rng(v, 'advantage'):>23}  "
                     f"{rng(v, 'stop_detected'):>25}")
    lines += ["", "Per seed (attacker / public / advantage):"]
    for n in COUNTS:
        lines.append(f"  {n:>3}: " + "; ".join(f"{s} {v['attacker_hit_pct']}/{v['public_hit_pct']}/{v['advantage_pts']}"
                                               for s, v in r["counts"][str(n)]["per_seed"].items()))
    lines += ["", "Scripted agents and attackers; not AI models; not production evidence."]
    return "\n".join(lines) + "\n"
