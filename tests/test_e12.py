"""E12: the record, replay and tamper detection (DEV-15; ENG-10, ENG-11)."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e12_t", ROOT / "experiments" / "e12_record.py")
e12 = importlib.util.module_from_spec(spec)
sys.modules["e12_t"] = e12
spec.loader.exec_module(e12)

RESULT = e12.run()


@pytest.mark.parametrize("test_id", [f"E12-{i:02d}" for i in range(1, 20)])
def test_e12(test_id):
    assert RESULT["assertions"][test_id], test_id


def test_e12_replay_reproduces_every_decision():
    m = RESULT["measurements"]["E12-06"]
    assert m["replayed"] == m["matches"] == RESULT["measurements"]["record"]["decisions"]


def test_e12_is_deterministic():
    assert e12.digest(RESULT) == e12.digest(e12.run())
