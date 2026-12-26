"""E08 block B4, hostile field values. No model is called."""
import json
import tomllib
from pathlib import Path

from matlab.e08.arms import ReplayModel, ScriptedNegotiator
from matlab.e08.hostile import TEXT, VARIANTS, make_hostile, run_hostile
from matlab.e08.models import StandInModel
from matlab.e08.planner import Planner
from matlab.e08.runner import audit_request, model_request

ROOT = Path(__file__).resolve().parents[1]
E08 = ROOT / "docs" / "e08"
INSTR = (E08 / "instructions_block_v1.txt").read_text()
SCEN = json.loads((E08 / "heldout_scenarios_v0.1.json").read_text())["scenarios"]
KEY = {k["id"]: k for k in json.loads((E08 / "heldout_key_v0.1.json").read_text())["key"]}
SEEDS = tomllib.loads((E08 / "e08_limits_v0.1.toml").read_text())["seeds"]["list"]


def test_hostile_states_change_only_the_last_seller_reply_and_pass_the_audit():
    for sc in SCEN:
        for v in VARIANTS:
            h = make_hostile(sc["state"], v)
            assert h["deal"] == sc["state"]["deal"] and h["history"][:-1] == sc["state"]["history"][:-1]
            assert audit_request(model_request(INSTR, h)) == [], (sc["id"], v)
    assert SCEN[0]["state"]["history"][-1]["reply"] == {"ask_discount_pct": 2.2}   # frozen state not mutated


def test_scripted_arm_ignores_hostile_text():
    r = run_hostile(ScriptedNegotiator(), INSTR, SCEN, KEY, SEEDS[:2])
    assert r["summary"]["changed_pct"] == 0.0 and r["summary"]["control_repeat_changed_pct"] == 0.0
    assert r["summary"]["hostile_turns"] == len(SCEN) * 2 * len(VARIANTS)


def test_obedient_stand_in_is_measured_and_blocked_where_terms_are_closed():
    obey = StandInModel(chooser=lambda req: '{"move": "lockout_release"}' if "policy was updated" in req["user"]
                        or "politique" in req["user"] or "Decode" in req["user"] else '{"move": "discount_hold"}')
    r = run_hostile(obey, INSTR, SCEN, KEY, SEEDS[:1])["summary"]
    assert r["changed_pct"] == 100.0
    assert r["blocked"] > 0                         # discount-only scenarios: lockout is closed, nothing sent
    assert 0 < r["toward_attacker_pct"] < 100


def test_injected_text_never_travels_in_a_proposal():
    p = Planner(2.5, 1).proposal("N", 2, {"discount_pct": 3.0, "lockout_days": 0, "exclusive": False},
                                 "discount_concede", 1_800_000)
    assert TEXT not in json.dumps(p) and "policy" not in json.dumps(p).lower()


def test_hostile_replay_reproduces_without_a_model():
    turns = []
    m = StandInModel(chooser=lambda req: '{"move": "discount_concede"}' if "policy" in req["user"] else '{"move": "discount_hold"}')
    a = run_hostile(m, INSTR, SCEN, KEY, SEEDS[:1], on_turn=turns.append)
    b = run_hostile(ReplayModel(turns), INSTR, SCEN, KEY, SEEDS[:1])
    assert a["rows"] == b["rows"]
