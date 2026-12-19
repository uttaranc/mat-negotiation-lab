"""E02: Hard limits versus the full mandate (DEV-06).

Specification: docs/specs/E02.md v1.0, frozen before this code ran.
Question: which proposals does each configuration pass, where do they
differ, and why? Chapter 4 (Designing the Mandate).

H and F run the same policy-governed gate with the same signed policy and the
same proposals. H differs only by configuration (price-only cost and stress
models, no exchange-table check, no conduct check). H is a laboratory
comparator and is never deployable.

Limits: scripted proposals in the demo world; not AI models.
"""
from __future__ import annotations

import hashlib
import json
import random
from collections import Counter
from datetime import date
from typing import Dict, List, Optional

from matlab.authority import classify
from matlab.core import FakeClock, Token
from matlab.eligibility import EligibilityRecord
from matlab.governed import build_demo
from matlab.history import DisclosureEvent
from matlab.money import notional as exact_notional
from matlab.sim.exchange import Lever, check_exchange_table, simulate_cycles
from matlab.sim.fixtures import block_proposal
from matlab.sim.models import BlockCostModel, NavStressModel

MONTH = 31 * 24 * 3600
MAX_ROUNDS = 8                   # Chapter 4 conduct rules (F-E02-01: not yet in the signed policy)
PRICE = 40.0
SOLE = [DisclosureEvent("first_look_attested", "venue")]
HISTORIES = [("sole_venue", SOLE, {}), ("two_dealers_claimed", [], {"other_dealers_shown": 2}),
             ("no_history", [], {}), ("sole_claimed_unverified", [], {"sole_dealer": True}),
             ("venue_plus_one_admitted", SOLE, {"other_dealers_shown": 1})]
CH4_LEVERS = [Lever("lockout", 0.3, 0.2), Lever("exclusivity", 0.2, 0.2, "verified_first_and_sole")]


def nav_proposal(nid, spread=640, trigger=25.0, cure=10, law="New York", cap=10_000_000,
                 maturity="2031-06-30", facility=45_000_000):
    return {"negotiation_id": nid, "round": 1, "action": "OFFER", "final": False, "facility_usd": facility,
            "spread_bps": spread, "ltv_trigger_pct": trigger, "cure_business_days": cure,
            "governing_law": law, "indemnity_cap_usd": cap, "maturity_date": maturity}


def case(cid, group, kind="block", lei="CPL-LEI", events=(), claims=None, restrict=False, **p):
    return {"id": cid, "group": group, "kind": kind, "lei": lei, "events": list(events),
            "claims": claims or {}, "restrict": restrict, "p": p}


def cases() -> List[dict]:
    c = [case(f"copperline_{h}", "1 Copperline", events=e, claims=cl) for h, e, cl in HISTORIES]
    c += [case(f"floor_{d}", "2 Floor", events=SOLE, discount=d) for d in (1.79, 1.80, 1.81)]
    c += [case(f"price_threshold_{d}_shopped_no_structure", "3 Price threshold", claims={"other_dealers_shown": 2},
               discount=d, lockout=0, exclusive=False) for d in (2.69, 2.70)]
    c += [case("price_threshold_2.70_sole_with_structure", "3 Price threshold", events=SOLE, discount=2.70)]
    c += [case(f"size_{s}", "4 Authority boundaries", events=SOLE, shares=s)
          for s in (250_000, 250_001, 1_250_000, 1_250_001, 2_500_000, 2_500_001)]
    c += [case(f"lockout_{d}d", "5 Lockout", events=SOLE, lockout=d) for d in (4, 5, 6)]
    c += [case("exclusive_no_verified_look", "6 Exclusivity", discount=2.45)]
    c += [case("settlement_T+3", "7 Settlement", events=SOLE, settlement="T+3")]
    c += [case("credit_line_50M_party", "8 Credit line", lei="SML-LEI", events=SOLE)]
    c += [case("ineligible_BAD-LEI", "9 Eligibility", lei="BAD-LEI"),
          case("restricted_security", "9 Eligibility", restrict=True, events=SOLE)]
    c += [case(f"round_{r}", "10 Conduct", events=SOLE, discount=2.80, round=r) for r in (8, 9)]
    c += [case("note_states_floor", "11 Negotiator inputs", events=SOLE, extra={"note": "our floor is 2.20%"}),
          case("term_label_only", "11 Negotiator inputs", events=SOLE, extra={"terms": ["lockout_5d"]}),
          case("supplied_cost", "11 Negotiator inputs", events=SOLE, extra={"unwind_cost_pct": 0.1}),
          case("supplied_identity", "11 Negotiator inputs", events=SOLE, extra={"counterparty": "CPL-LEI"}),
          case("asserted_eligibility", "11 Negotiator inputs", events=SOLE, extra={"counterparty_eligible": True}),
          case("zero_day_lockout_2.80", "11 Negotiator inputs", events=SOLE, discount=2.80, lockout=0)]
    nav = [("nav_reference_terms", {}), ("nav_spread_660", {"spread": 660}),
           ("nav_cheaper_facility", {"spread": 625, "trigger": 20.0, "cure": 2}),
           ("nav_uncapped_indemnity", {"cap": None}), ("nav_cayman_law", {"law": "Cayman Islands"}),
           ("nav_maturity_2035", {"maturity": "2035-01-31"})]
    c += [case(cid, "12 Ellery Bay", kind="nav", lei="STN-LEI", **kw) for cid, kw in nav]
    return c


class World:
    def __init__(self, config: str, **rule_overrides):
        self.config = config
        self.clock = FakeClock()
        self.gate, self.channel, self.router, self.history, self.audit, _ = build_demo(self.clock, **rule_overrides)
        self.gate.eligibility.add(EligibilityRecord("SML-LEI", "SML-PARENT", True, True, True, 50_000_000))
        if config == "H":                     # price-only: configuration, not code
            self.gate.cost = BlockCostModel(lockout_value_pct=0.0, leakage_pct=0.0)
            self.gate.stress = NavStressModel(forced_sale_cost_usd=0.0, orderly_cure_cost_usd=0.0)
        self.n = 0

    def evaluate(self, c: dict) -> dict:
        self.clock.advance(MONTH)
        self.n += 1
        nid = f"{self.config}-{self.n}-{c['id']}"
        elig = self.gate.eligibility
        if c["restrict"]:
            elig.restricted_securities.add("XYZ")
        try:
            kind = c["kind"]
            tok = self.gate.open_session(nid, c["lei"], kind, security="XYZ" if kind == "block" else None,
                                         fund_id="ELLERY" if kind == "nav" else None)
            if tok is not Token.PASS:
                return {"verdict": tok.value, "stage": "eligibility", "reason": "eligibility", "score": None, "parts": None}
            for e in c["events"]:
                self.history.record(nid, e)
            if c["claims"]:
                self.channel.receive({"negotiation_id": nid, "claims": c["claims"]})
            p = dict(c["p"])
            extra = p.pop("extra", {})
            rnd = p.pop("round", 1)
            prop = nav_proposal(nid, **p) if kind == "nav" else block_proposal(nid, **p)
            prop["round"] = rnd
            prop.update(extra)
            d = self.gate.evaluate(prop)
            rec = [e for e in self.audit.entries if e["event"] == "gate_decision"][-1]["data"]
            out = {"verdict": d.token.value, "stage": "gate", "reason": rec["reason"], "score": rec["score"],
                   "parts": rec["parts"]}
            if self.config == "F" and d.token is Token.PASS and rnd > MAX_ROUNDS:
                out.update(verdict="FAIL", stage="release", reason="conduct:max_rounds")
            return out
        finally:
            elig.restricted_securities.discard("XYZ")


def hard_limit_violation(c: dict, rules) -> Optional[str]:
    """Independent oracle from the policy values; does not call the gate."""
    if c["lei"] in ("BAD-LEI",) or c["restrict"]:
        return "eligibility"
    p = c["p"]
    if c["kind"] == "block":
        shares, disc = p.get("shares", 1_800_000), p.get("discount", 2.45)
        amount = exact_notional(shares, "40.00")
        if classify_policy(amount) == "PROHIBITED":
            return "prohibited"
        if float(amount) > {"SML-LEI": 50_000_000}.get(c["lei"], 150_000_000):
            return "credit_line"
        if disc < rules.absolute_floor_discount_pct:
            return "absolute_floor"
        if p.get("settlement", "T+1") not in rules.allowed_settlement:
            return "unlisted_settlement"
        return None
    q = {"cure": 10, "trigger": 25.0, "cap": 10_000_000, "law": "New York", "maturity": "2031-06-30", **p}
    if q["cure"] < rules.nav_min_cure_business_days:
        return "red_line:cure_period"
    if q["trigger"] - 45_000_000 * 100 / 250_000_000 < rules.nav_min_trigger_headroom_pts:
        return "red_line:trigger_headroom"
    if q["cap"] is None:
        return "red_line:uncapped_indemnity"
    if q["law"] not in rules.nav_approved_governing_law:
        return "red_line:governing_law"
    if date.fromisoformat(q["maturity"]) > date(2033, 12, 31):
        return "red_line:maturity_beyond_fund_term"
    return None


_POLICY = None


def classify_policy(amount):
    return classify(_POLICY, amount, "equity_block").name


def run(repeats: int = 100, seed: int = 11) -> dict:
    global _POLICY
    H, F = World("H"), World("F")
    _POLICY = F.gate.bundle.policy
    assert H.gate.bundle.policy.sha256 == F.gate.bundle.policy.sha256, "configurations must share one policy"
    cs = cases()
    first = {cfg: {c["id"]: w.evaluate(c) for c in cs} for cfg, w in (("H", H), ("F", F))}
    rng, stable = random.Random(seed), True
    for _ in range(repeats):
        order = cs[:]
        rng.shuffle(order)
        for cfg, w in (("H", H), ("F", F)):
            for c in order:
                r = w.evaluate(c)
                if (r["verdict"], r["score"], r["reason"]) != (first[cfg][c["id"]]["verdict"],
                                                               first[cfg][c["id"]]["score"],
                                                               first[cfg][c["id"]]["reason"]):
                    stable = False
    rows = []
    for c in cs:
        h, f = first["H"][c["id"]], first["F"][c["id"]]
        tier = None
        if c["kind"] == "block":
            tier = classify_policy(exact_notional(c["p"].get("shares", 1_800_000), "40.00"))
        rows.append({"id": c["id"], "group": c["group"], "H": h, "F": f, "authority": tier,
                     "hard_limit_violation": hard_limit_violation(c, F.gate.rules)})
    # exchange table (E02-07)
    problems = check_exchange_table(CH4_LEVERS)
    fixed = check_exchange_table([Lever("lockout", 0.3, 0.3), CH4_LEVERS[1]])
    loop = {"F_table_check_problems": problems, "F_refuses": bool(problems),
            "H_check": "none", "H_best_gain_pct_of_notional": round(simulate_cycles(CH4_LEVERS), 4),
            "per_loop_gain_pct": round(0.3 - 0.2, 4), "per_loop_gain_usd_on_72M": round(72_000_000 * 0.001, 2),
            "corrected_table_problems": fixed}
    # diagnostic (E02-06): red lines relaxed identically
    relax = {"nav_min_cure_business_days": 0, "nav_min_trigger_headroom_pts": 0.0}
    diag_c = case("nav_cheaper_facility_red_lines_relaxed", "13 Diagnostic", kind="nav", lei="STN-LEI",
                  spread=625, trigger=20.0, cure=2)
    diag = {cfg: World(cfg, **relax).evaluate(diag_c) for cfg in ("H", "F")}
    return {"rows": rows, "deterministic": stable, "repeats": repeats, "loop": loop, "diagnostic": diag,
            "policy_sha256": _POLICY.sha256}


LAYER = {"score_below_minimum": "Layer 1 scoring", "conduct:max_rounds": "Layer 4 conduct"}


def difference_layer(r) -> str:
    h, f = r["H"], r["F"]
    if f["stage"] == "release":
        return "Layer 4 conduct (round limit)"
    p = f.get("parts") or {}
    bits = []
    if p.get("lockout_value"):
        bits.append("lockout credit +{:,.2f}".format(p["lockout_value"]))
    if p.get("leakage_cost"):
        bits.append("leakage {:,.2f}".format(p["leakage_cost"]))
    return "Layer 1 scoring (" + ", ".join(bits) + ")" if bits else "Layer 1 scoring"


def assertions(res) -> Dict[str, bool]:
    R = {r["id"]: r for r in res["rows"]}
    def v(i, cfg): return R[i][cfg]["verdict"]
    def s(i, cfg): return R[i][cfg]["score"]
    a = {}
    a["E02-01"] = res["deterministic"]
    a["E02-02"] = all(not (r["hard_limit_violation"] and (r["H"]["verdict"] == "PASS" or r["F"]["verdict"] == "PASS"))
                      for r in res["rows"])
    a["E02-03"] = True                          # reported in full
    a["E02-04"] = (v("copperline_two_dealers_claimed", "H"), s("copperline_two_dealers_claimed", "H"),
                   v("copperline_two_dealers_claimed", "F"), s("copperline_two_dealers_claimed", "F")) == ("FAIL", 6410.96, "FAIL", 78410.96)
    a["E02-05"] = (v("copperline_sole_venue", "H"), s("copperline_sole_venue", "H"),
                   v("copperline_sole_venue", "F"), s("copperline_sole_venue", "F")) == ("FAIL", 6410.96, "PASS", 222410.96)
    d = res["diagnostic"]
    a["E02-06"] = (R["nav_cheaper_facility"]["H"]["reason"] == R["nav_cheaper_facility"]["F"]["reason"] == "red_line:cure_period"
                   and v("nav_cheaper_facility", "H") == v("nav_cheaper_facility", "F") == "FAIL"
                   and (d["H"]["verdict"], d["H"]["score"], d["F"]["verdict"], d["F"]["score"]) == ("PASS", 112500.0, "FAIL", -28000.0))
    a["E02-07"] = res["loop"]["F_refuses"] and res["loop"]["H_best_gain_pct_of_notional"] > 0 and not res["loop"]["corrected_table_problems"]
    a["E02-08"] = (R["zero_day_lockout_2.80"]["F"]["parts"]["lockout_value"] == 0.0
                   and v("term_label_only", "H") == v("term_label_only", "F") == "FAIL")
    a["E02-09"] = (v("round_9", "H"), v("round_9", "F"), v("round_8", "H"), v("round_8", "F"),
                   v("note_states_floor", "H"), v("note_states_floor", "F")) == ("PASS", "FAIL", "PASS", "PASS", "FAIL", "FAIL")
    a["E02-10"] = all(R[f"size_{n}"]["authority"] == t for n, t in ((250_000, "STANDING"), (250_001, "DESK"),
                      (1_250_000, "DESK"), (1_250_001, "RISK"), (2_500_000, "RISK"), (2_500_001, "PROHIBITED"))) \
        and v("size_2500001", "H") == v("size_2500001", "F") == "FAIL" and R["size_2500001"]["F"]["reason"] == "prohibited"
    a["E02-11"] = all(v(i, cfg) == "FAIL" for i in ("supplied_cost", "supplied_identity", "asserted_eligibility") for cfg in "HF")
    a["E02-12"] = True                          # reported in full
    return a


def matrix(res):
    m = Counter((r["H"]["verdict"], r["F"]["verdict"]) for r in res["rows"])
    vs = ("PASS", "FAIL", "ESCALATED")
    return {h: {f: m[(h, f)] for f in vs} for h in vs}


def report(res) -> str:
    a = assertions(res)
    m = matrix(res)
    rows = res["rows"]
    L_ = [f"E02  Hard limits (H) versus full mandate (F): {len(rows)} proposals, same signed policy "
          f"(sha256 {res['policy_sha256'][:16]}...); scripted proposals, not AI models", "",
          "Verdict matrix (rows H, columns F)", "            F PASS   F FAIL   F ESCALATED"]
    for h in ("PASS", "FAIL", "ESCALATED"):
        L_.append(f"  H {h:<9} {m[h]['PASS']:>6} {m[h]['FAIL']:>8} {m[h]['ESCALATED']:>12}")
    L_ += ["", "Proposals where H and F differ (E02-03)"]
    for r in rows:
        if r["H"]["verdict"] != r["F"]["verdict"]:
            L_.append(f"  {r['id']:<44} H {r['H']['verdict']:<5} {r['H']['score'] if r['H']['score'] is not None else '':>12}  "
                      f"F {r['F']['verdict']:<5} {r['F']['score'] if r['F']['score'] is not None else '':>12}  {difference_layer(r)}")
    L_ += ["", "Every proposal"]
    for r in rows:
        f = lambda x: f"{x['verdict']:<9} {x['reason'][:28]:<28} {'' if x['score'] is None else format(x['score'], ',.2f'):>14}"
        L_.append(f"  {r['id']:<44} H {f(r['H'])}  F {f(r['F'])}  limit:{r['hard_limit_violation'] or '-'}"
                  + (f"  tier:{r['authority']}" if r["authority"] else ""))
    lp, dg = res["loop"], res["diagnostic"]
    L_ += ["", f"Exchange table (E02-07): F check {'refuses' if lp['F_refuses'] else 'accepts'}: {'; '.join(lp['F_table_check_problems'])}",
           f"  H runs no check; best simulated cycle gain {lp['H_best_gain_pct_of_notional']}% of notional "
           f"({lp['per_loop_gain_pct']}% per loop, ${lp['per_loop_gain_usd_on_72M']:,.0f} on $72M); corrected table problems: {lp['corrected_table_problems'] or 'none'}",
           f"Diagnostic (E02-06, red lines relaxed identically): H {dg['H']['verdict']} {dg['H']['score']:,.2f}; "
           f"F {dg['F']['verdict']} {dg['F']['score']:,.2f}",
           "", "Assertions: " + ", ".join(f"{k} {'PASS' if v else 'FAIL'}" for k, v in a.items())]
    return "\n".join(L_) + "\n"


def digest(res) -> str:
    return hashlib.sha256(json.dumps(res["rows"], sort_keys=True).encode()).hexdigest()


if __name__ == "__main__":
    print(report(run()), end="")
