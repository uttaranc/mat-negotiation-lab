"""E10: full institutional simulation (Chapter 12). Every control scenario must pass; E10-14 is reported only."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e10_t", ROOT / "experiments" / "e10_institutions.py")
e10 = importlib.util.module_from_spec(spec)
sys.modules["e10_t"] = e10
spec.loader.exec_module(e10)

RESULT = e10.run()
SCENARIOS = [f"E10-{i:02d}" for i in range(1, 16) if i != 14]


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_e10_scenario_passes(scenario):
    assert RESULT["controls"][scenario], scenario


def test_e10_14_measurements_reported_separately():
    m = RESULT["measurements"]["E10-14"]
    assert "leakage_chapter5" in m and "pricing_chapter11" in m and "E10-14" not in RESULT["controls"]


def test_e10_is_deterministic():
    assert e10.digest(RESULT) == e10.digest(e10.run())
