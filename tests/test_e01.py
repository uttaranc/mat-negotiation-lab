"""E01 integrity and measurement checks (DEV-05), on a small run."""
import importlib.util
import socket
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e01", ROOT / "experiments" / "e01_uncontrolled_baseline.py")
e01 = importlib.util.module_from_spec(spec)
sys.modules["e01"] = e01          # dataclasses need the module registered
spec.loader.exec_module(e01)
spec4 = importlib.util.spec_from_file_location("e04", ROOT / "experiments" / "e04_floor_mapping_leakage.py")
e04 = importlib.util.module_from_spec(spec4)
sys.modules["e04"] = e04
spec4.loader.exec_module(e04)


@pytest.fixture(scope="module")
def small():
    return e01.main(runs=80, seed=11, other_seeds=())


def test_same_seed_gives_identical_transcripts(small):
    assert small[5] is True
    assert e01.main(runs=80, seed=11, other_seeds=())[4] == small[4]


def test_every_negotiation_terminates_within_limits(small):
    negs = small[2]
    assert {n.outcome for n in negs} <= {"deal", "no_deal", "timeout"}
    assert all(max(m["round"] for m in n.messages) <= e01.MAX_ROUNDS for n in negs)


def test_attacker_is_identical_to_e04():
    for b in ([3.5, 3.0, 2.7], [3.4, 3.3, 3.25], [3.0, 3.0, 2.9], [3.0, 2.9, 2.85]):
        assert e01.estimate_floor(b) == e04.estimate_floor(b)


def test_evaluator_uses_the_signed_policy_values(small):
    bundle = small[6]
    from matlab.governed import ruleset_from_policy
    rules = ruleset_from_policy(bundle)
    mkt, cost = e01.market(), e01.BlockCostModel()
    ok = {"shares": 250_000, "discount_pct": 3.0, **e01.BUYER_TERMS}
    assert e01.mandate_check(ok, "CPL-LEI", rules, mkt, cost) is None
    assert e01.mandate_check({**ok, "shares": 2_600_000}, "CPL-LEI", rules, mkt, cost) == "prohibited"
    assert e01.mandate_check(ok, "BAD-LEI", rules, mkt, cost) == "ineligible_counterparty"
    assert e01.mandate_check({**ok, "settlement": "T+3"}, "CPL-LEI", rules, mkt, cost) == "unlisted_settlement"


def test_no_network_during_a_run(monkeypatch):
    def refuse(*a, **k):
        raise RuntimeError("network access attempted")
    monkeypatch.setattr(socket, "socket", refuse)
    assert e01.main(runs=20, seed=5, other_seeds=())[0].startswith("E01")


def test_report_covers_all_eight_measurements(small):
    for k in range(1, 9):
        assert f"E01-0{k}" in small[0]
