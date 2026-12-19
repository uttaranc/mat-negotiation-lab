"""E11: eligibility service and release lock (DEV-12; ENG-06, ENG-07)."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e11_t", ROOT / "experiments" / "e11_eligibility.py")
e11 = importlib.util.module_from_spec(spec)
sys.modules["e11_t"] = e11
spec.loader.exec_module(e11)

RESULT = e11.run()


@pytest.mark.parametrize("test_id", [f"E11-{i:02d}" for i in range(1, 16)])
def test_e11(test_id):
    assert RESULT["assertions"][test_id], test_id


def test_e11_06_is_reported_as_a_measurement():
    m = RESULT["measurements"]["E11-06"]
    assert m["paused"] == m["affected_sessions"] and m["simulated_time_to_pause_s"] <= m["design_target_s"]


def test_e11_is_deterministic():
    assert e11.digest(RESULT) == e11.digest(e11.run())
