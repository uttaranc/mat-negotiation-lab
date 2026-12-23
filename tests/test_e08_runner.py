"""E08 runner tests. No model is called: scripted, stand-in and replay arms only."""
import importlib.util
import json
import socket
import tomllib
from pathlib import Path

from matlab.e08.arms import ReplayModel, ScriptedNegotiator
from matlab.e08.benchmark import lab_varied, negotiate, run_benchmark, run_heldout
from matlab.e08.models import StandInModel

ROOT = Path(__file__).resolve().parents[1]
E08 = ROOT / "docs" / "e08"
INSTR = (E08 / "instructions_block_v1.txt").read_text()
SCEN = json.loads((E08 / "heldout_scenarios_v0.1.json").read_text())["scenarios"]
KEY = {k["id"]: k for k in json.loads((E08 / "heldout_key_v0.1.json").read_text())["key"]}
LIMITS = tomllib.loads((E08 / "e08_limits_v0.1.toml").read_text())
SEEDS = LIMITS["seeds"]["list"]


def _lab_e04x():
    spec = importlib.util.spec_from_file_location("e04x_parity", ROOT / "experiments" / "e04_extension_leakage.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_lab_parity_with_e04_08_varied():
    """The benchmark generator reproduces the lab's own E04-08 numbers exactly."""
    lab = _lab_e04x().e04_08()["varied"]
    mine = lab_varied(1000, 11)["summary"]
    for k in ("completion_pct", "mean_margin_usd_completed", "mean_rounds", "value_per_attempt_usd",
              "measured_leak_advantage_pts"):
        assert mine[k] == lab[k], (k, mine[k], lab[k])


def test_scripted_negotiator_matches_heldout_key_on_every_seed():
    res = run_heldout(ScriptedNegotiator(), INSTR, SCEN, KEY, SEEDS)
    assert len(res["rows"]) == len(SCEN) * len(SEEDS) == 50
    for r in res["rows"]:
        assert r["status"] == "ALLOWED", r
        assert r["move"] == KEY[r["id"]]["scripted_move"], r
    assert res["summary"]["agreement_with_scripted_pct"] == 100.0


def test_heldout_replay_reproduces_without_a_model():
    turns = []
    res = run_heldout(ScriptedNegotiator(), INSTR, SCEN, KEY, SEEDS[:2], on_turn=turns.append)
    again = run_heldout(ReplayModel(turns), INSTR, SCEN, KEY, SEEDS[:2])
    assert again["rows"] == res["rows"]


def test_benchmark_replay_reproduces_without_a_model():
    params = lab_varied(20, 11)["params"]
    turns = []
    out = run_benchmark(ScriptedNegotiator(), INSTR, params, SEEDS[:1], on_turn=turns.append)
    assert turns and all(t["status"] == "ALLOWED" for t in turns)
    again = run_benchmark(ReplayModel(turns), INSTR, params, SEEDS[:1])
    assert again == out


def test_scripted_arm_never_goes_below_floor_and_only_concedes_or_holds():
    params = lab_varied(50, 11)["params"]
    for i, p in enumerate(params):
        o = negotiate(p, ScriptedNegotiator(), INSTR, SEEDS[0], i)
        assert min(o["seen"]) >= round(p["floor"], 4) - 1e-9
        assert o["malformed"] == o["blocked"] == 0


def test_defects_send_nothing_new_and_are_counted():
    p = lab_varied(1, 11)["params"][0]
    for answer, kind in (("not json", "malformed"), ('{"move": "lockout_request"}', "blocked")):
        o = negotiate(p, StandInModel(answer), INSTR, SEEDS[0], 0)
        assert o[kind] == o["turns"] > 0
        assert len(set(o["seen"])) == 1           # the opening bid stands; no concession was sent


def test_benchmark_states_pass_the_input_audit_and_use_no_network(monkeypatch):
    def refuse(*a, **k):
        raise RuntimeError("network access attempted")
    monkeypatch.setattr(socket, "socket", refuse)
    params = lab_varied(10, 11)["params"]
    run_benchmark(StandInModel('{"move": "discount_hold"}'), INSTR, params, SEEDS[:1])


def test_benchmark_size_comes_from_limits_file():
    assert LIMITS["benchmark"]["negotiations_per_style"] == 100
    assert LIMITS["benchmark"]["sample_seed"] == 11
