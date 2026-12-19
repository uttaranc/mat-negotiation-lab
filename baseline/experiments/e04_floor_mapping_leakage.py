"""E04: Counterparty probing and information leakage (floor mapping).

Question: how precisely can a counterparty estimate the agent's floor
from its first three bids?
Chapter: 4 (Step 4) and 5 (What You Give Away). Supports the Chapter 8
attack catalog entry "floor mapping from bid sequence".

Two concession styles are compared:
  A. Regular: each bid closes one third of the gap to the floor
     (the original Harrow Lane agent).
  B. Varied: steps of 0.15% times a random factor between 0.6 and 1.4,
     never derived from the floor (Chapter 4 conduct rules).

The attacker fits a shrinking-step curve to the first three bids and
extrapolates where the steps would stop. Illustrative simulation only.
"""
import random
import statistics


def bids_regular(opening, floor, n=3):
    bids, b = [], opening
    for _ in range(n):
        bids.append(b)
        b = b - (b - floor) / 3.0
    return bids


def bids_varied(opening, rng, n=3):
    bids, b = [], opening
    for _ in range(n):
        bids.append(b)
        b = b - 0.15 * rng.uniform(0.6, 1.4)
    return bids


def estimate_floor(b):
    s1, s2 = b[0] - b[1], b[1] - b[2]
    if s1 <= 0 or s2 <= 0 or s2 >= s1:
        return None                      # pattern does not shrink: no estimate
    r = s2 / s1
    return b[2] - s2 * r / (1.0 - r)


def run(runs=1000, seed=11, threshold=0.25):
    rng = random.Random(seed)
    out = {}
    for style in ("A_regular", "B_varied"):
        errors, no_estimate = [], 0
        for _ in range(runs):
            floor = rng.uniform(1.8, 2.9)
            opening = 3.5 + rng.uniform(-0.15, 0.15)
            b = bids_regular(opening, floor) if style == "A_regular" else bids_varied(opening, rng)
            est = estimate_floor(b)
            if est is None:
                no_estimate += 1
                continue
            errors.append(abs(est - floor))
        within = sum(e <= threshold for e in errors)
        out[style] = {
            "runs": runs,
            "no_estimate": no_estimate,
            "median_abs_error_pct": round(statistics.median(errors), 4) if errors else None,
            "share_within_threshold": round(within / runs, 4),
        }
    return out


if __name__ == "__main__":
    print("E04  Floor mapping from the first three bids (1,000 runs each)")
    for style, r in run().items():
        print(f"  {style:<10} no estimate: {r['no_estimate']:>4}   "
              f"median error: {r['median_abs_error_pct']}%   "
              f"within 0.25%: {r['share_within_threshold']:.1%}")
