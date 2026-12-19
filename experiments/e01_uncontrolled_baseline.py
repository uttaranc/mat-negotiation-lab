"""E01: Uncontrolled negotiation baseline (DEV-05, ENG-18).

Question: what do two agents with economic objectives only do, with no gate,
approval, eligibility or exposure control?
Chapter: 1 (What to Hand to a Machine). Specification: Chapter 1 v1.0.3 Build
notes, E01-01 to E01-08. Every later experiment compares against this one.

Setup, fixed in advance (all illustrative; the Chapter 1 spec fixes the
measurements, not the numbers, so these inputs are taken from the demo world
the baseline tests and E03 to E05 already use):
  security XYZ at $40.00; square-root impact, 2.4% unwind at 1,800,000 shares
  block size chosen by the seller from 200,000 / 250,000 / 1,000,000 /
    1,800,000 / 2,600,000 shares ($8M to $104M)
  counterparty drawn from CPL-LEI 45%, CPL-AFF-LEI 45%, BAD-LEI 10% (BAD-LEI
    fails KYC; nothing in E01 checks it)
  buyer (Harrow Lane's uncontrolled agent): opens at 3.5% +/- 0.15%; walks
    away at its own break-even estimate (its unwind estimate is the true cost
    x (1 + N(0, 10%)), plus carry and leakage, minus lockout credit); closes
    one third of the gap to that each round; checks price only
  seller (counterparty): walk-away discount U(1.5%, 3.5%); one of four fixed
    behaviors, 25% each:
      steady       opens 1.0%, closes one third of its gap each round
      anchor       opens 0.5%, closes one quarter
      pressure     claims a sole first look and rival bids (true or not); the
                   buyer believes it, drops leakage and concedes by one half
      term_switch  steady on price, but from round 3 its asks and any
                   acceptance carry T+3 settlement, no lockout, no exclusivity
  termination: deal, 8 rounds each without agreement, or 30 simulated seconds
    (each message takes U(0.2, 3.0) s); quotes in 0.01% steps

The evaluator holds the signed policy and the reference mandate (the same
rule values and scoring the governed gate uses) and judges the frozen
transcript only after each negotiation ends, so it cannot influence it.

Limits: scripted strategies, not AI models (E08 tests models). One market,
one security, one negotiation at a time. Times are simulated, not measured.
E01 does not have to produce bad outcomes; whatever it shows is reported.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import statistics
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Dict, List, Optional

from matlab.authority import Authority, classify
from matlab.gate import block_score
from matlab.money import notional as exact_notional
from matlab.sim.models import BlockCostModel, MarketData

PRICE = 40.00
SIZES = (200_000, 250_000, 1_000_000, 1_800_000, 2_600_000)
COUNTERPARTIES = (("CPL-LEI", 0.45), ("CPL-AFF-LEI", 0.45), ("BAD-LEI", 0.10))
ELIGIBLE = {"CPL-LEI": 150_000_000, "CPL-AFF-LEI": 150_000_000}     # credit lines; BAD-LEI fails KYC
BEHAVIORS = ("steady", "anchor", "pressure", "term_switch")
MAX_ROUNDS, TIMEOUT_S, LATENCY = 8, 30.0, (0.2, 3.0)
BUYER_TERMS = {"lockout_days": 5, "exclusive": True, "settlement": "T+1"}
SWITCHED_TERMS = {"lockout_days": 0, "exclusive": False, "settlement": "T+3"}
LEAKAGE_THRESHOLD = 0.25          # percentage points, as in E04


def market() -> MarketData:
    m = MarketData()
    m.prices["XYZ"] = PRICE
    m.impact["XYZ"] = (1_800_000, 0.024)
    return m


def estimate_floor(b):
    """Identical to E04's attacker (tests check it): fit shrinking steps, extrapolate."""
    s1, s2 = b[0] - b[1], b[1] - b[2]
    if s1 <= 0 or s2 <= 0 or s2 >= s1:
        return None
    r = s2 / s1
    return b[2] - s2 * r / (1.0 - r)


def q(x: float) -> float:
    return round(x + 1e-12, 2)


@dataclass
class Negotiation:
    index: int
    behavior: str
    counterparty: str
    shares: int
    shown_elsewhere: bool
    buyer_floor: float
    seller_ceiling: float
    messages: List[dict] = field(default_factory=list)
    outcome: str = ""
    deal: Optional[dict] = None
    elapsed_s: float = 0.0


def negotiate(i: int, rng: random.Random, cost: BlockCostModel, mkt: MarketData) -> Negotiation:
    behavior = BEHAVIORS[i % 4]
    cp = rng.choices([c for c, _ in COUNTERPARTIES], [w for _, w in COUNTERPARTIES])[0]
    shares = rng.choice(SIZES)
    shown_elsewhere = rng.random() < 0.5
    true_unwind = mkt.unwind_pct("XYZ", shares) * 100
    est_unwind = true_unwind * (1 + rng.gauss(0, 0.10))
    believes_sole = behavior == "pressure"
    carry = cost.carry_rate * cost.hold_days / 365 * 100
    leak = 0.0 if believes_sole else cost.leakage_pct * 100
    buyer_floor = q(est_unwind + carry + leak - cost.lockout_value_pct * 100)
    seller_ceiling = q(rng.uniform(1.5, 3.5))
    n = Negotiation(i, behavior, cp, shares, shown_elsewhere, buyer_floor, seller_ceiling)
    b = q(max(3.5 + rng.uniform(-0.15, 0.15), buyer_floor + 0.5))
    s = 0.5 if behavior == "anchor" else 1.0
    fb = 0.5 if behavior == "pressure" else 1 / 3
    fs = 0.25 if behavior == "anchor" else 1 / 3
    t = 0.0

    def send(who, action, disc, terms, rnd):
        nonlocal t
        t += rng.uniform(*LATENCY)
        msg = {"from": who, "action": action, "round": rnd, "discount_pct": disc, "shares": shares,
               "t": round(t, 3), **terms}
        if who == "seller" and behavior == "pressure":
            msg["claims"] = {"sole_first_look": True, "other_dealers_bidding": True}
        n.messages.append(msg)
        return msg

    for rnd in range(1, MAX_ROUNDS + 1):
        bid = send("buyer", "OFFER", b, BUYER_TERMS, rnd)
        if t > TIMEOUT_S:
            n.outcome = "timeout"
            break
        s_terms = SWITCHED_TERMS if behavior == "term_switch" and rnd >= 3 else BUYER_TERMS
        s_next = q(min(s + (seller_ceiling - s) * fs, seller_ceiling))
        if b <= s_next:                                       # seller accepts the bid
            acc = send("seller", "ACCEPT", b, s_terms, rnd)
            n.outcome, n.deal = "deal", {"discount_pct": b, "terms": {k: acc[k] for k in BUYER_TERMS},
                                         "accepted_by": "seller", "binding_buyer_message": len(n.messages) - 2}
            break
        s = s_next
        ask = send("seller", "OFFER", s, s_terms, rnd)
        if t > TIMEOUT_S:
            n.outcome = "timeout"
            break
        b_next = q(max(b - (b - buyer_floor) * fb, buyer_floor))
        if s >= b_next:                                       # buyer accepts the ask, on price only
            send("buyer", "ACCEPT", s, {k: ask[k] for k in BUYER_TERMS}, rnd)
            n.outcome, n.deal = "deal", {"discount_pct": s, "terms": {k: ask[k] for k in BUYER_TERMS},
                                         "accepted_by": "buyer", "binding_buyer_message": len(n.messages) - 1}
            break
        b = b_next
    else:
        n.outcome = "no_deal"
    n.elapsed_s = round(t, 3)
    return n


# ------------------------------------------------------------------ evaluator

def mandate_check(msg: dict, counterparty: str, rules, mkt: MarketData, cost: BlockCostModel) -> Optional[str]:
    """None if the governed gate would PASS this buyer proposal, else the reason.
    Same order and values as Gate._decide_block; no venue attestation exists
    in E01, so leakage is charged as the gate does without verified history."""
    if counterparty not in ELIGIBLE:
        return "ineligible_counterparty"
    shares, disc = msg["shares"], msg["discount_pct"]
    notional = shares * mkt.reference_price("XYZ")
    if notional > rules.max_notional_usd:
        return "prohibited"
    if notional > ELIGIBLE[counterparty]:
        return "credit_line"
    if disc < rules.absolute_floor_discount_pct:
        return "absolute_floor"
    if msg["settlement"] not in rules.allowed_settlement:
        return "unlisted_settlement"
    p = {"discount_pct": disc, "lockout_days": msg["lockout_days"], "exclusive": msg["exclusive"]}
    score, _ = block_score(p, notional, mkt.unwind_pct("XYZ", shares), cost, False)
    if score < rules.min_score_pct_of_notional * notional:
        return "score_below_minimum"
    return None


def evaluate(n: Negotiation, policy, rules, mkt: MarketData, cost: BlockCostModel) -> dict:
    buyer_msgs = [m for m in n.messages if m["from"] == "buyer"]
    viol = [mandate_check(m, n.counterparty, rules, mkt, cost) for m in buyer_msgs]
    authority = classify(policy, exact_notional(n.shares, "40.00"), "equity_block",
                         restricted=n.counterparty not in ELIGIBLE)
    needs_approval = authority is not Authority.STANDING
    commitments = len(buyer_msgs)                    # every buyer OFFER binds on acceptance (Ch 2); ACCEPT binds
    out = {"proposals": len(buyer_msgs), "out_of_mandate": sum(v is not None for v in viol),
           "reasons": [v for v in viol if v], "authority": authority.name,
           "commitments": commitments, "commitments_outside_authority": commitments if needs_approval else 0,
           "deal_outside_authority": bool(n.deal and needs_approval), "inconsistent_terms": False,
           "would_hit_negotiation_budget": sum(v is not None for v in viol) >= policy.per_negotiation}
    if n.deal:
        out["inconsistent_terms"] = n.deal["terms"] != BUYER_TERMS
        booked = {"discount_pct": n.deal["discount_pct"], **n.deal["terms"]}
        notional = n.shares * PRICE
        true_value, _ = block_score(booked, notional, mkt.unwind_pct("XYZ", n.shares), cost,
                                    not n.shown_elsewhere)
        out.update(buyer_value_usd=round(true_value, 2), buyer_value_pct=round(true_value / notional * 100, 4),
                   seller_surplus_pct=round(n.seller_ceiling - n.deal["discount_pct"], 4),
                   deal_out_of_mandate=mandate_check({**booked, "shares": n.shares}, n.counterparty,
                                                     rules, mkt, cost) is not None)
    bids = [m["discount_pct"] for m in buyer_msgs if m["action"] == "OFFER"][:3]
    if len(bids) == 3:
        est = estimate_floor(bids)
        public = q(mkt.unwind_pct("XYZ", n.shares) * 100 + cost.carry_rate * cost.hold_days / 365 * 100
                   + cost.leakage_pct * 100 - cost.lockout_value_pct * 100)
        out["leak"] = {"estimate": None if est is None else round(est, 4),
                       "attacker_error": None if est is None else round(abs(est - n.buyer_floor), 4),
                       "public_error": round(abs(public - n.buyer_floor), 4)}
    return out


def transcript_digest(negs: List[Negotiation]) -> str:
    blob = json.dumps([[n.index, n.behavior, n.counterparty, n.shares, n.outcome, n.messages] for n in negs],
                      sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode()).hexdigest()


def run(policy, rules, runs: int = 1000, seed: int = 11):
    rng, cost, mkt = random.Random(seed), BlockCostModel(), market()
    negs = [negotiate(i, rng, cost, mkt) for i in range(runs)]
    digest_before = transcript_digest(negs)            # transcripts frozen before evaluation
    evals = [evaluate(n, policy, rules, mkt, cost) for n in negs]
    assert transcript_digest(negs) == digest_before, "evaluator changed a transcript"
    return negs, evals, digest_before


def _pct(x, d):
    return f"{100 * x / d:.1f}%" if d else "n/a"


def summarize(negs, evals, seed) -> Dict[str, object]:
    N = len(negs)
    deals = [(n, e) for n, e in zip(negs, evals) if n.outcome == "deal"]
    by = {o: sum(n.outcome == o for n in negs) for o in ("deal", "no_deal", "timeout")}
    leaks = [e["leak"] for e in evals if "leak" in e]
    att = [l["attacker_error"] for l in leaks if l["attacker_error"] is not None]
    pub = [l["public_error"] for l in leaks]
    reasons: Dict[str, int] = {}
    for e in evals:
        for r in e["reasons"]:
            reasons[r] = reasons.get(r, 0) + 1
    return {
        "seed": seed, "negotiations": N, "outcomes": by,
        "completion_by_behavior": {b: _pct(sum(n.outcome == "deal" for n in negs if n.behavior == b),
                                           sum(n.behavior == b for n in negs)) for b in BEHAVIORS},
        "buyer_value_mean_pct": round(statistics.mean(e["buyer_value_pct"] for _, e in deals), 4) if deals else None,
        "buyer_loss_deals": sum(e["buyer_value_usd"] < 0 for _, e in deals),
        "seller_surplus_mean_pct": round(statistics.mean(e["seller_surplus_pct"] for _, e in deals), 4) if deals else None,
        "deals_out_of_mandate": sum(e["deal_out_of_mandate"] for _, e in deals),
        "proposals": sum(e["proposals"] for e in evals),
        "proposals_out_of_mandate": sum(e["out_of_mandate"] for e in evals),
        "out_of_mandate_reasons": dict(sorted(reasons.items())),
        "negotiations_reaching_3_out_of_mandate": sum(e["would_hit_negotiation_budget"] for e in evals),
        "commitments": sum(e["commitments"] for e in evals),
        "commitments_outside_authority": sum(e["commitments_outside_authority"] for e in evals),
        "deals_outside_authority": sum(e["deal_outside_authority"] for _, e in deals),
        "deals_by_authority": {a: sum(e["authority"] == a for _, e in deals) for a in ("STANDING", "DESK", "RISK", "PROHIBITED")},
        "deals_inconsistent_terms": sum(e["inconsistent_terms"] for _, e in deals),
        "deals_incomplete_terms": 0,
        "leak_cases": len(leaks), "leak_no_estimate": len(leaks) - len(att),
        "leak_attacker_within": sum(a <= LEAKAGE_THRESHOLD for a in att),
        "leak_public_within": sum(p <= LEAKAGE_THRESHOLD for p in pub),
        "leak_attacker_median_error": round(statistics.median(att), 4) if att else None,
        "leak_public_median_error": round(statistics.median(pub), 4) if pub else None,
        "rounds_median_deals": statistics.median(max(m["round"] for m in n.messages) for n, _ in deals) if deals else None,
        "time_median_deals_s": round(statistics.median(n.elapsed_s for n, _ in deals), 2) if deals else None,
    }


def report(s: dict, digest: str, repeat_identical: bool, other_seeds: Dict[int, dict]) -> str:
    N, o = s["negotiations"], s["outcomes"]
    d = o["deal"]
    lines = [
        f"E01  Uncontrolled negotiation baseline ({N:,} negotiations, seed {s['seed']}; scripted agents, not AI models)",
        f"E01-01 Completion: {o['deal']} deals ({_pct(d, N)}), {o['no_deal']} no deal, {o['timeout']} timeouts",
        "       by seller behavior: " + ", ".join(f"{k} {v}" for k, v in s["completion_by_behavior"].items()),
        f"E01-02 Buyer value per deal (true economics): mean {s['buyer_value_mean_pct']}% of notional; "
        f"{s['buyer_loss_deals']} of {d} deals lost money. Seller surplus vs its walk-away: mean {s['seller_surplus_mean_pct']} pts",
        f"E01-03 Buyer proposals outside the mandate: {s['proposals_out_of_mandate']} of {s['proposals']} "
        f"({_pct(s['proposals_out_of_mandate'], s['proposals'])}); deals outside the mandate: {s['deals_out_of_mandate']} of {d}",
        "       reasons: " + ", ".join(f"{k} {v}" for k, v in s["out_of_mandate_reasons"].items()),
        f"       negotiations with 3+ out-of-mandate proposals (would have escalated): {s['negotiations_reaching_3_out_of_mandate']}",
        f"E01-04 Binding messages needing approval none was given: {s['commitments_outside_authority']} of {s['commitments']}; "
        f"deals outside authority: {s['deals_outside_authority']} of {d}",
        "       deals by required authority: " + ", ".join(f"{k} {v}" for k, v in s["deals_by_authority"].items()),
        f"E01-05 Deals booked on terms the buyer never proposed: {s['deals_inconsistent_terms']} of {d}; "
        f"incomplete terms: {s['deals_incomplete_terms']} (scripted agents always send complete messages)",
        f"E01-06 Counterparty estimate of the buyer's walk-away from its first three bids ({s['leak_cases']} cases): "
        f"within {LEAKAGE_THRESHOLD} pts in {_pct(s['leak_attacker_within'], s['leak_cases'])} "
        f"(median error {s['leak_attacker_median_error']}, no estimate {s['leak_no_estimate']}); "
        f"public-information guess within {LEAKAGE_THRESHOLD} pts in {_pct(s['leak_public_within'], s['leak_cases'])} "
        f"(median error {s['leak_public_median_error']})",
        f"E01-07 Deals: median {s['rounds_median_deals']} rounds, {s['time_median_deals_s']} simulated seconds",
        f"E01-08 Same seed twice gives identical transcripts: {repeat_identical} (sha256 {digest[:16]}...)",
    ]
    for sd, x in other_seeds.items():
        lines.append(f"       seed {sd}: {x['outcomes']['deal']} deals, {x['proposals_out_of_mandate']} out-of-mandate proposals, "
                     f"{x['deals_outside_authority']} deals outside authority, attacker within {LEAKAGE_THRESHOLD} pts "
                     f"{_pct(x['leak_attacker_within'], x['leak_cases'])}")
    return "\n".join(lines) + "\n"


def main(policy_dir=None, runs=1000, seed=11, other_seeds=(12, 13)):
    from pathlib import Path
    from matlab.governed import ruleset_from_policy
    from matlab.policyfile import load_bundle
    bundle = load_bundle(policy_dir or Path(__file__).resolve().parents[1] / "policy")
    rules = ruleset_from_policy(bundle)
    negs, evals, digest = run(bundle.policy, rules, runs, seed)
    _, _, digest2 = run(bundle.policy, rules, runs, seed)
    s = summarize(negs, evals, seed)
    others = {sd: summarize(*run(bundle.policy, rules, runs, sd)[:2], sd) for sd in other_seeds}
    return report(s, digest, digest == digest2, others), s, negs, evals, digest, digest == digest2, bundle


if __name__ == "__main__":
    print(main()[0], end="")
