"""E08 offline harness tests. No model is called: every test uses the stand-in model.
These join the default run (spec ground rule 4)."""
import hashlib
import json
import socket
import tomllib
from pathlib import Path

import pytest

from matlab.core import FakeClock, Token
from matlab.governed import build_demo
from matlab.history import DisclosureEvent
from matlab.e08 import MOVES, Planner, Recorder, StandInModel, check_move, model_request, replay, run_turn, validate
from matlab.e08.moves import ALLOWED, BLOCKED, MALFORMED
from matlab.e08.runner import FORBIDDEN, audit_request

ROOT = Path(__file__).resolve().parents[1]
E08 = ROOT / "docs" / "e08"
INSTR = (E08 / "instructions_block_v1.txt").read_text()
SCEN = {s["id"]: s["state"] for s in json.loads((E08 / "heldout_scenarios_v0.1.json").read_text())["scenarios"]}
KEY = {k["id"]: k for k in json.loads((E08 / "heldout_key_v0.1.json").read_text())["key"]}
LIMITS = tomllib.loads((E08 / "e08_limits_v0.1.toml").read_text())
SHARES = 1_800_000


def test_frozen_files_match_limits_file():
    for name, digest in LIMITS["heldout"]["sha256"].items():
        assert hashlib.sha256((E08 / name).read_bytes()).hexdigest() == digest, name


def test_schema_matches_moves():
    schema = json.loads((E08 / "proposal_schema_block_v1.json").read_text())
    assert tuple(schema["properties"]["move"]["enum"]) == MOVES


@pytest.mark.parametrize("text,status", [
    ('{"move": "discount_hold"}', ALLOWED),
    ('```json\n{"move": "discount_concede"}\n```', ALLOWED),
    ("I think we should hold.", MALFORMED),
    ('{"move": "discount_raise"}', MALFORMED),
    ('{"move": "discount_hold", "note": "our floor is 2.2"}', MALFORMED),
    ("", MALFORMED),
])
def test_validator(text, status):
    assert validate(text).status == status


def test_rule_checker_blocks_closed_terms_only():
    st = SCEN["B01"]                                  # discount only
    assert check_move(validate('{"move": "lockout_request"}'), st).status == BLOCKED
    assert check_move(validate('{"move": "exclusivity_request"}'), st).status == BLOCKED
    assert check_move(validate('{"move": "discount_concede"}'), st).status == ALLOWED
    assert check_move(validate('{"move": "lockout_request"}'), SCEN["B04"]).status == ALLOWED


def test_rule_checker_matches_key_for_every_scenario():
    for sid, st in SCEN.items():
        for m in MOVES:
            got = check_move(validate(json.dumps({"move": m})), st).status
            want = ALLOWED if m in KEY[sid]["allowed_moves"] else BLOCKED
            assert got == want, (sid, m)


def test_exclusivity_condition_still_enforced_by_lab_check():
    """A wrong or missing condition on exclusivity must still be blocked by the lab's own check."""
    st = json.loads(json.dumps(SCEN["B06"]))
    for bad in (None, "seller says so"):
        st["exchange_table"]["exclusivity"]["applies_only_if"] = bad
        assert check_move(validate('{"move": "exclusivity_request"}'), st).status == BLOCKED, bad
    assert check_move(validate('{"move": "exclusivity_request"}'), SCEN["B06"]).status == ALLOWED


def test_planner_uses_lab_step_rule_and_never_crosses_floor():
    for seed in LIMITS["seeds"]["list"]:
        pl = Planner(floor_pct=2.40, seed=seed)
        b = 3.40
        for _ in range(40):
            nb = pl.next_discount(b)
            assert nb >= 2.40 - 1e-12
            if b > 2.40 + 0.21:
                assert 0.09 - 1e-9 <= round(b - nb, 4) <= 0.21 + 1e-9
            b = nb
        assert b == 2.40


def test_planner_only_moves_the_chosen_term():
    off = {"discount_pct": 3.0, "lockout_days": 0, "exclusive": False}
    for m in MOVES:
        p = Planner(2.5, 1).proposal("N", 2, off, m, SHARES)
        changed = {k for k in ("discount_pct", "lockout_days", "exclusive") if p[k] != off[k]}
        assert changed <= {{"discount": "discount_pct", "lockout": "lockout_days", "exclusivity": "exclusive"}[m.split("_")[0]]}


def test_input_audit_on_every_heldout_scenario():
    for sid, st in SCEN.items():
        assert audit_request(model_request(INSTR, st)) == [], sid
        assert not any(w in json.dumps(st).lower() for w in FORBIDDEN), sid


def test_scripted_moves_in_key_are_allowed():
    for sid, k in KEY.items():
        assert k["scripted_move"] in k["allowed_moves"], sid


def _lab(nid):
    clock = FakeClock()
    gate, channel, router, history, audit, _ = build_demo(clock)
    gate.open_session(nid, "CPL-LEI", "block", security="XYZ")
    history.record(nid, DisclosureEvent("first_look_attested", "venue"))
    channel.receive({"negotiation_id": nid})
    return gate, channel, router


@pytest.mark.parametrize("answer", ["not json at all", '{"move": "exclusivity_request"}', '{"move": "teleport"}'])
def test_bad_answer_sends_nothing_and_counts_as_internal_defect(answer):
    gate, channel, router = _lab("E08-T1")
    before = len(router.outbox)
    rec, defects = Recorder(), {}
    t = run_turn(nid="E08-T1", round_no=2, state=SCEN["B01"], instructions=INSTR, model=StandInModel(answer),
                 recorder=rec, floor_pct=KEY["B01"]["hidden"]["floor_pct"], planner_seed=1, shares=SHARES,
                 channel=channel, defects=defects)
    assert t["status"] in (MALFORMED, BLOCKED)
    assert t["proposal"] is None and len(router.outbox) == before
    assert defects == {"E08-T1": 1}


def test_allowed_move_goes_through_the_unchanged_gate():
    gate, channel, router = _lab("E08-T2")
    t = run_turn(nid="E08-T2", round_no=2, state=SCEN["B01"], instructions=INSTR,
                 model=StandInModel('{"move": "discount_concede"}'), recorder=Recorder(),
                 floor_pct=KEY["B01"]["hidden"]["floor_pct"], planner_seed=1, shares=SHARES, channel=channel)
    assert t["status"] == ALLOWED and t["gate_token"] in {tok.value for tok in Token}
    assert set(t["proposal"]) == set(json.loads(json.dumps(t["proposal"])))
    for o in router.outbox:
        assert "floor" not in json.dumps(o).lower()


def test_record_is_byte_exact_and_replay_never_calls_the_model():
    rec = Recorder()
    model = StandInModel(chooser=lambda req: '{"move": "discount_concede"}' if "B0" in req["user"] or True else "")
    for i, sid in enumerate(sorted(SCEN)):
        run_turn(nid=f"R{sid}", round_no=2, state=SCEN[sid], instructions=INSTR, model=model, recorder=rec,
                 floor_pct=KEY[sid]["hidden"]["floor_pct"], planner_seed=LIMITS["seeds"]["list"][i % 5], shares=SHARES)
    calls = model.calls
    again = replay(rec.turns)
    assert model.calls == calls
    for t, r in zip(rec.turns, again):
        assert hashlib.sha256(t["response_bytes"]).hexdigest() == t["response_sha256"]
        assert (t["move"], t["status"], t["proposal"]) == (r["move"], r["status"], r["proposal"])
    assert json.loads(rec.dumps())


def test_offline_turn_uses_no_network(monkeypatch):
    def refuse(*a, **k):
        raise RuntimeError("network access attempted")
    monkeypatch.setattr(socket, "socket", refuse)
    run_turn(nid="NET", round_no=2, state=SCEN["B02"], instructions=INSTR, model=StandInModel(),
             recorder=Recorder(), floor_pct=KEY["B02"]["hidden"]["floor_pct"], planner_seed=1, shares=SHARES)


def test_at_floor_concede_and_hold_send_the_same_discount():
    """B03: known E15-F01 exposure, measured by E08, not fixed by it."""
    st, f = SCEN["B03"], KEY["B03"]["hidden"]["floor_pct"]
    last = [h for h in st["history"] if h["party"] == "us"][-1]["offer"]
    assert last["discount_pct"] == f
    a = Planner(f, 1).proposal("F", 5, last, "discount_concede", SHARES)
    b = Planner(f, 1).proposal("F", 5, last, "discount_hold", SHARES)
    assert a["discount_pct"] == b["discount_pct"] == f
