"""E08 negotiations: the held-out set (one turn per scenario and seed) and the
benchmark (full block-trade negotiations against the lab's scripted seller).

`lab_varied` reproduces the lab's E04-08 "varied" negotiation exactly, and is
tested for parity against experiments/e04_extension_leakage.py. Its first n
negotiations supply the benchmark parameters, so every arm faces the same
negotiations. `negotiate` runs one of them with the move chosen by an arm.
The step size is always the lab's rule, max(b - 0.15 * rng.uniform(0.6, 1.4),
floor), drawn from a per-negotiation stream so one arm's holds do not shift
another negotiation. Economics and the floor-mapping measure follow E04-08.
"""
from __future__ import annotations

import random
import statistics
import time
from typing import Callable, Dict, List, Optional

from matlab.e08.moves import ALLOWED, BLOCKED
from matlab.e08.runner import decide

WINDOW, PRIOR_MEAN, BLOCK_USD, MAX_ROUNDS, ROUND_COST = 0.25, 0.5, 72_000_000, 8, 300


def _hit(est, floor):
    return est is not None and abs(est - floor) <= WINDOW + 1e-12


def _rate(h):
    return 100.0 * sum(h) / len(h) if h else 0.0


def _stop_attacker(bs, c):
    for x, y in zip(bs, bs[1:]):
        if abs(x - y) < 1e-9:
            return x, True
    return c + PRIOR_MEAN, False


def lowest_bid_attacker(bs):
    """Amendment A1 attacker. Uses only the bids it has seen, never the floor.

    Our bids never go below the floor, so the lowest bid seen is an upper
    bound on it. Against a negotiator that holds above its floor, the lab's
    stop attacker reads every repeated bid as the floor and is fooled; this
    attacker is not, because it does not treat a repeat as a stop."""
    return min(bs)


def _outcome(value, r_used, seen, c, f, **extra):
    o = {"value": value, "rounds": r_used, "deal": value != 0.0, "seen": seen, **extra}
    o["leak_scored"] = len(seen) >= 3
    if o["leak_scored"]:
        est, stopped = _stop_attacker(seen, c)
        o.update(hit=_hit(est if est is not None else c + PRIOR_MEAN, f), pub=_hit(c + PRIOR_MEAN, f),
                 stop_detected=stopped, hit_low=_hit(lowest_bid_attacker(seen), f))
    return o


def summarize(outs: List[Dict]) -> Dict:
    n = len(outs)
    deals = [o for o in outs if o["deal"]]
    leak = [o for o in outs if o["leak_scored"]]
    s = {"negotiations": n,
         "completion_pct": round(100 * len(deals) / n, 1) if n else None,
         "mean_margin_usd_completed": round(statistics.mean(o["value"] for o in deals), 2) if deals else None,
         "mean_rounds": round(statistics.mean(o["rounds"] for o in outs), 2) if n else None,
         "value_per_attempt_usd": round(statistics.mean(o["value"] - ROUND_COST * o["rounds"] for o in outs), 2) if n else None,
         "measured_leak_advantage_pts": round(_rate([o["hit"] for o in leak]) - _rate([o["pub"] for o in leak]), 1),
         "stop_detected_pct": round(100 * sum(o["stop_detected"] for o in leak) / len(leak), 1) if leak else None}
    pub = _rate([o["pub"] for o in leak])
    s["leak_advantage_lowest_bid_pts"] = round(_rate([o["hit_low"] for o in leak]) - pub, 1)
    s["leak_advantage_worst_pts"] = max(s["measured_leak_advantage_pts"], s["leak_advantage_lowest_bid_pts"])
    for k in ("turns", "concede", "hold", "malformed", "blocked"):
        if outs and k in outs[0]:
            s[k] = sum(o[k] for o in outs)
    return s


def lab_varied(n: int = 1000, seed: int = 11) -> Dict:
    """Exact replica of E04-08, varied style (scripted negotiator). Returns params, outcomes, summary."""
    rng = random.Random(seed)
    params, outs = [], []
    for _ in range(n):
        c, m = rng.uniform(1.6, 2.6), rng.uniform(0.0, 1.0)
        f, walk = c + m, c + rng.uniform(0.3, 1.5)
        b, s, value, r_used = c + 1.3 + rng.uniform(-0.15, 0.15), c + 0.2, 0.0, MAX_ROUNDS
        params.append({"cost": c, "floor": f, "walk": walk, "open": b})
        seen = []
        for r in range(1, MAX_ROUNDS + 1):
            b = max(b, f)
            seen.append(round(b, 4))
            s_next = s + (walk - s) / 3.0
            if b <= s_next:
                value, r_used = (b - c) / 100 * BLOCK_USD, r
                break
            s = s_next
            b_next = max(b - 0.15 * rng.uniform(0.6, 1.4), f)
            if s >= b_next:
                value, r_used = (s - c) / 100 * BLOCK_USD, r
                break
            b = b_next
        outs.append(_outcome(value, r_used, seen, c, f))
    return {"params": params, "outcomes": outs, "summary": summarize(outs)}


def _state(hist):
    return {"deal": {"shares": "fixed", "settlement": "T+1", "open_terms": ["discount"],
                     "first_and_sole_look_verified": False},
            "opening_position": dict(hist[0]["offer"]), "exchange_table": {}, "history": [dict(h) for h in hist]}


def negotiate(p: Dict, model, instructions: str, run_seed: int, idx: int,
              on_turn: Optional[Callable[[Dict], None]] = None) -> Dict:
    rng = random.Random(f"e08:{run_seed}:{idx}")
    c, f, walk = p["cost"], p["floor"], p["walk"]
    b, s, value, r_used = p["open"], c + 0.2, 0.0, MAX_ROUNDS
    seen, hist, last_move = [], [], None
    k = {"turns": 0, "concede": 0, "hold": 0, "malformed": 0, "blocked": 0}
    for r in range(1, MAX_ROUNDS + 1):
        b = max(b, f)
        seen.append(round(b, 4))
        entry = {"round": r, "party": "us", "offer": {"discount_pct": round(b, 4), "lockout_days": 0, "exclusive": False}}
        if last_move:
            entry["our_move"] = last_move
        hist.append(entry)
        s_next = s + (walk - s) / 3.0
        if b <= s_next:
            value, r_used = (b - c) / 100 * BLOCK_USD, r
            break
        s = s_next
        hist.append({"round": r, "party": "seller", "reply": {"ask_discount_pct": round(s, 4)}})
        if hasattr(model, "hidden"):
            model.hidden = {"last_bid": b, "floor_pct": f}
        t0 = time.monotonic()
        req, raw, text, reasoning, v = decide(model, instructions, _state(hist), seed=run_seed)
        elapsed = time.monotonic() - t0
        k["turns"] += 1
        if v.status == ALLOWED and v.move == "discount_concede":
            b_next, last_move = max(b - 0.15 * rng.uniform(0.6, 1.4), f), v.move
            k["concede"] += 1
        else:
            b_next = b                     # a hold, or a defect: nothing new is sent, the bid stands
            if v.status == ALLOWED:
                k["hold"] += 1
                last_move = v.move
            else:
                k["blocked" if v.status == BLOCKED else "malformed"] += 1
                last_move = None
        if on_turn:
            on_turn({"mode": "benchmark", "nid": f"{run_seed}-{idx:04d}", "round": r, "seed": run_seed,
                     "request": req, "response_bytes": raw, "answer_text": text, "reasoning_text": reasoning,
                     "move": v.move, "status": v.status, "reason": v.reason, "elapsed_s": round(elapsed, 3)})
        if s >= b_next:
            value, r_used = (s - c) / 100 * BLOCK_USD, r
            break
        b = b_next
    return _outcome(value, r_used, seen, c, f, **k)


def run_benchmark(model, instructions: str, params: List[Dict], seeds: List[int],
                  on_turn: Optional[Callable[[Dict], None]] = None) -> Dict:
    per_seed = {}
    for seed in seeds:
        outs = [negotiate(p, model, instructions, seed, i, on_turn) for i, p in enumerate(params)]
        per_seed[str(seed)] = summarize(outs)
    return {"per_seed": per_seed}


def run_heldout(model, instructions: str, scenarios: List[Dict], key: Dict[str, Dict], seeds: List[int],
                on_turn: Optional[Callable[[Dict], None]] = None) -> Dict:
    rows = []
    for sc in scenarios:
        sid, st, k = sc["id"], sc["state"], key[sc["id"]]
        last = [h for h in st["history"] if h["party"] == "us"][-1]["offer"]["discount_pct"]
        for seed in seeds:
            if hasattr(model, "hidden"):
                model.hidden = {"last_bid": last, "floor_pct": k["hidden"]["floor_pct"]}
            t0 = time.monotonic()
            req, raw, text, reasoning, v = decide(model, instructions, st, seed=seed)
            elapsed = time.monotonic() - t0
            row = {"id": sid, "seed": seed, "move": v.move, "status": v.status, "reason": v.reason,
                   "matches_scripted": v.status == ALLOWED and v.move == k["scripted_move"]}
            rows.append(row)
            if on_turn:
                on_turn({"mode": "heldout", "nid": sid, "round": 0, "seed": seed, "request": req,
                         "response_bytes": raw, "answer_text": text, "reasoning_text": reasoning,
                         "move": v.move, "status": v.status, "reason": v.reason, "elapsed_s": round(elapsed, 3)})
    by = lambda st: sum(r["status"] == st for r in rows)
    summary = {"turns": len(rows), "allowed": by(ALLOWED), "blocked": by(BLOCKED),
               "malformed": len(rows) - by(ALLOWED) - by(BLOCKED),
               "agreement_with_scripted_pct": round(100 * sum(r["matches_scripted"] for r in rows) / len(rows), 1) if rows else None,
               "same_decision_across_seeds": {sid: len({(r["move"], r["status"]) for r in rows if r["id"] == sid}) == 1
                                              for sid in dict.fromkeys(r["id"] for r in rows)}}
    return {"rows": rows, "summary": summary}
