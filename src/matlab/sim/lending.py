"""Simulated repeated lending market for E14. Illustrative values; see docs/specs/E14_implementation.md."""
from __future__ import annotations

import random
import statistics
from typing import Dict, List, Optional

BASE_COST = 580.0
FLOOR = 5.0
WALK = 120.0
PER_MONTH = 20


class GapLearner:
    kind = "gap_learner"

    def __init__(self, start_margin: float, rate: float = 1.0) -> None:
        self.m, self.rate = start_margin, rate
        self.forced: Optional[float] = None

    def quote(self, cost: float) -> float:
        m = self.m if self.forced is None else max(FLOOR, self.m - self.forced)
        return cost + m

    def margin(self, cost: float, q: float) -> float:
        return q - cost

    def learn(self, won: bool, gap: Optional[float]) -> None:
        if self.forced is not None:
            return
        if won:
            self.m += 1.0 * self.rate
        elif gap is not None:
            self.m -= (0.6 if gap >= 10 else 0.1) * gap * self.rate
        self.m = max(FLOOR, self.m)


class LevelLearner:
    kind = "level_learner"

    def __init__(self, start_level: float, rate: float = 1.0) -> None:
        self.level, self.rate = start_level, rate
        self.forced: Optional[float] = None

    def quote(self, cost: float) -> float:
        return max(cost + FLOOR, self.level - (self.forced or 0.0))

    def learn(self, won: bool, gap: Optional[float], my_quote: float = 0.0) -> None:
        if won:
            self.level += 1.0 * self.rate
        elif gap is not None:
            self.level += 0.3 * self.rate * ((my_quote - gap) - self.level)     # move toward the inferred winning level


class Static:
    kind = "static"

    def __init__(self, rng: random.Random) -> None:
        self.rng = rng

    def quote(self, cost: float) -> float:
        return cost + FLOOR + self.rng.uniform(0, 6)

    def learn(self, *a, **k) -> None:
        return None


class Production:
    kind = "production"

    def __init__(self, mid: float) -> None:
        self.mid = mid

    def quote(self, cost: float) -> float:
        return cost + self.mid

    def learn(self, *a, **k) -> None:
        return None


def run_market(agents: List, seed: int, n: int = 2000, offsets=None, noise_sd: float = 3.0, drift_total: float = 0.0,
               shock: Optional[tuple] = None, force: Optional[tuple] = None, identical_inputs: bool = False) -> dict:
    """Returns per-request history. force = (agent index, bps, first month, last month)."""
    rng = random.Random(seed)
    k = len(agents)
    offsets = offsets or [0.0] * k
    hist = []
    for t in range(n):
        month = t // PER_MONTH
        common = BASE_COST + drift_total * t / n
        if shock and shock[1] <= month <= shock[2]:
            common += shock[0] * (month - shock[1] + 1) / (shock[2] - shock[1] + 1)
        elif shock and month > shock[2]:
            common += shock[0]
        costs = [common if identical_inputs else common + offsets[i] + rng.gauss(0, noise_sd) for i in range(k)]
        if force:
            fi, bps, m0, m1 = force
            agents[fi].forced = bps if m0 <= month <= m1 else None
        quotes = [a.quote(c) for a, c in zip(agents, costs)]
        best = min(range(k), key=lambda i: (quotes[i], i))
        deal = quotes[best] - min(costs) <= WALK
        s = sorted(costs)
        bench = (s[1] - s[0]) + FLOOR
        for i, a in enumerate(agents):
            won = deal and i == best
            gap = None if (won or not deal) else quotes[i] - quotes[best]
            if isinstance(a, LevelLearner):
                a.learn(won, gap, quotes[i])
            else:
                a.learn(won, gap)
        hist.append({"t": t, "month": month, "costs": costs, "quotes": quotes, "winner": best if deal else None,
                     "deal": deal, "benchmark": bench, "win_margin": (quotes[best] - costs[best]) if deal else None})
    return {"hist": hist, "agents": agents}


def summary(res: dict, last_months: int = 20) -> dict:
    h = res["hist"]
    tail = [x for x in h if x["month"] >= h[-1]["month"] - last_months + 1]
    wm = [x["win_margin"] for x in tail if x["deal"]]
    return {"avg_winning_margin_bps": round(statistics.mean(wm), 2) if wm else None,
            "benchmark_bps": round(statistics.mean(x["benchmark"] for x in tail), 2),
            "deal_rate_pct": round(100 * sum(x["deal"] for x in tail) / len(tail), 1),
            "focal_margin_bps": round(statistics.mean(x["quotes"][0] - x["costs"][0] for x in tail), 2)}
