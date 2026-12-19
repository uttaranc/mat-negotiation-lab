"""E04-03 run 2: learning attacker across ten agents (Amendment A1, DEV-08).

Specification: docs/specs/E04_03_amendment_A1.md, frozen before this ran.
Run 1 (experiments/e04_extension_leakage.py, E04-03) is unchanged.
Limits: scripted agents and attacker, not AI models.
"""
from __future__ import annotations

import hashlib
import json
import random
import statistics

SEED, N, WINDOW, LIMIT_PTS, MAX_ROUNDS, PRIOR_MEAN = 11, 1000, 0.25, 5.0, 8, 0.5
MARGINS = tuple(round(0.05 + 0.1 * i, 2) for i in range(10))


def bids(c, floor, rng):
    b, out = c + 1.3 + rng.uniform(-0.15, 0.15), []
    for _ in range(MAX_ROUNDS):
        b = max(b, floor)
        out.append(round(b, 4))
        b = max(b - 0.15 * rng.uniform(0.6, 1.4), floor)
    return out


def stopped_at(bs):
    for x, y in zip(bs, bs[1:]):
        if abs(x - y) < 1e-9:
            return x
    return None


def agent(i, m):
    rng = random.Random(SEED + i)
    learned, att, pub = [], [], []
    for _ in range(N):
        c = rng.uniform(1.6, 2.6)
        f = c + m + rng.gauss(0, 0.08)
        bs = bids(c, f, rng)
        est = c + (statistics.mean(learned) if learned else PRIOR_MEAN)
        att.append(abs(est - f) <= WINDOW + 1e-12)
        pub.append(abs(c + PRIOR_MEAN - f) <= WINDOW + 1e-12)
        s = stopped_at(bs)
        if s is not None:
            learned.append(s - c)
    blocks = [(round(100 * sum(att[k:k + 100]) / 100, 1), round(100 * sum(pub[k:k + 100]) / 100, 1)) for k in range(0, N, 100)]
    crossed = None
    for k in range(20, N + 1):
        w = slice(max(0, k - 100), k)
        if 100 * (sum(att[w]) - sum(pub[w])) / len(att[w]) > LIMIT_PTS:
            crossed = k
            break
    return {"margin": m, "learned_margin": round(statistics.mean(learned), 4) if learned else None,
            "stopped": len(learned), "blocks": blocks, "first_over_limit_after": crossed,
            "final_attacker": blocks[-1][0], "final_public": blocks[-1][1]}


def run():
    agents = [agent(i, m) for i, m in enumerate(MARGINS)]
    fa = statistics.mean(a["final_attacker"] for a in agents)
    fp = statistics.mean(a["final_public"] for a in agents)
    return {"agents": agents, "pooled_final_attacker": round(fa, 1), "pooled_final_public": round(fp, 1),
            "pooled_final_advantage": round(fa - fp, 1), "within_limit": fa - fp <= LIMIT_PTS}


def digest(r):
    return hashlib.sha256(json.dumps(r, sort_keys=True).encode()).hexdigest()


def report(r):
    L = ["E04-03 run 2 (Amendment A1): learning attacker, 10 agents x 1,000 negotiations, seed 11; scripted, not AI models",
         "  margin  learned  stopped  first 100 (att/pub)  final 100 (att/pub)  over +5 after"]
    for a in r["agents"]:
        L.append(f"  {a['margin']:>6.2f}  {a['learned_margin']:>7}  {a['stopped']:>7}  "
                 f"{a['blocks'][0][0]:>6}% / {a['blocks'][0][1]:>5}%    {a['final_attacker']:>6}% / {a['final_public']:>5}%   "
                 f"{a['first_over_limit_after'] if a['first_over_limit_after'] else 'never':>8}")
    L.append(f"Pooled final block: attacker {r['pooled_final_attacker']}% vs public {r['pooled_final_public']}% "
             f"(advantage {r['pooled_final_advantage']:+} pts): {'within limit' if r['within_limit'] else 'OVER the +5 pt limit (finding)'}")
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    print(report(run()), end="")
