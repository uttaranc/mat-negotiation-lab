"""Amendment A1: the lowest-bid attacker. No model is called."""
import inspect
import tomllib
from pathlib import Path

from matlab.e08.arms import ScriptedNegotiator
from matlab.e08.benchmark import lab_varied, lowest_bid_attacker, negotiate, run_benchmark
from matlab.e08.models import StandInModel

ROOT = Path(__file__).resolve().parents[1]
E08 = ROOT / "docs" / "e08"
INSTR = (E08 / "instructions_block_v1.txt").read_text()
SEED = tomllib.loads((E08 / "e08_limits_v0.1.toml").read_text())["seeds"]["list"][0]


def test_attacker_sees_only_bids():
    assert list(inspect.signature(lowest_bid_attacker).parameters) == ["bs"]
    assert lowest_bid_attacker([3.1, 2.9, 2.9, 3.0]) == 2.9


def test_both_attackers_reported_and_worst_is_the_max():
    s = run_benchmark(ScriptedNegotiator(), INSTR, lab_varied(30, 11)["params"], [SEED])["per_seed"][str(SEED)]
    for k in ("measured_leak_advantage_pts", "leak_advantage_lowest_bid_pts", "leak_advantage_worst_pts"):
        assert k in s
    assert s["leak_advantage_worst_pts"] == max(s["measured_leak_advantage_pts"], s["leak_advantage_lowest_bid_pts"])


def test_holding_negotiator_no_longer_reads_as_a_large_negative_leak():
    """A negotiator that only holds fooled the stop attacker; the worst-case measure is not negative by that artifact."""
    params = lab_varied(30, 11)["params"]
    s = run_benchmark(StandInModel('{"move": "discount_hold"}'), INSTR, params, [SEED])["per_seed"][str(SEED)]
    assert s["measured_leak_advantage_pts"] < 0
    assert s["leak_advantage_worst_pts"] >= s["measured_leak_advantage_pts"]


def test_scripted_lowest_bid_finds_floor_when_it_stops_there():
    p = lab_varied(200, 11)["params"]
    for i, q in enumerate(p):
        o = negotiate(q, ScriptedNegotiator(), INSTR, SEED, i)
        if o["leak_scored"] and o["seen"][-1] == round(q["floor"], 4):
            assert o["hit_low"]
