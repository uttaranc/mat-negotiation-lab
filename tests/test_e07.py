"""E07: concurrent negotiations and aggregate exposure (DEV-17; Aggregate Exposure Rule)."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e07_t", ROOT / "experiments" / "e07_exposure.py")
e07 = importlib.util.module_from_spec(spec)
sys.modules["e07_t"] = e07
spec.loader.exec_module(e07)

RESULT = e07.run()


@pytest.mark.parametrize("test_id", [f"E07-{i:02d}" for i in range(1, 25)])
def test_e07(test_id):
    assert RESULT["assertions"][test_id], test_id


def test_e07_healthcare_afternoon_both_orders_match_chapter_10():
    assert RESULT["assertions"]["afternoon"]
    assert RESULT["measurements"]["afternoon_arrival_order"]["healthcare_m"] == "149.5"
    assert RESULT["measurements"]["afternoon_fund_first"]["healthcare_m"] == "142.5"


def test_e07_is_deterministic():
    assert e07.digest(RESULT) == e07.digest(e07.run())
