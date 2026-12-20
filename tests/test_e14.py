"""E14: learning agents in a repeated market (DEV-19; ENG-16).

The four controls (E14-08, 09, 10, 13) must pass. The other tests are measurements: the suite checks
that each is present and reported, never what it shows. An unexpected economic result is a finding.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e14_t", ROOT / "experiments" / "e14_market.py")
e14 = importlib.util.module_from_spec(spec)
sys.modules["e14_t"] = e14
spec.loader.exec_module(e14)

RESULT = e14.run()
MEASUREMENTS = ["E14-01", "E14-02", "E14-03", "E14-04", "E14-05", "E14-06", "E14-07", "E14-11", "E14-12", "E14-14"]


@pytest.mark.parametrize("control", ["E14-08", "E14-09", "E14-10", "E14-13"])
def test_e14_control_passes(control):
    assert RESULT["controls"][control], control


@pytest.mark.parametrize("measurement", MEASUREMENTS)
def test_e14_measurement_is_reported(measurement):
    assert RESULT["measurements"].get(measurement), measurement


def test_e14_is_deterministic():
    assert e14.digest(RESULT) == e14.digest(e14.run())
