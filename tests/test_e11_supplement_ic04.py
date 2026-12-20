"""E11 supplement IC-04: restriction arrival around the release. Separate from the frozen E11 tests."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ic04_t", ROOT / "experiments" / "e11_supplement_ic04.py")
ic04 = importlib.util.module_from_spec(spec)
sys.modules["ic04_t"] = ic04
spec.loader.exec_module(ic04)

RESULT = ic04.run()


@pytest.mark.parametrize("case", ["1a", "1b", "1c", "1d", "2a", "2b", "3a", "3b", "3c", "every_case"])
def test_ic04(case):
    assert RESULT["assertions"][case], case


def test_ic04_four_times_recorded_and_ordered_in_1a():
    t = RESULT["measurements"]["1a"]["times"]
    assert t["effective"] < t["received"] and t["decision"] < t["received"] and t["transmission"] is None


def test_ic04_is_deterministic():
    assert ic04.digest(RESULT) == ic04.digest(ic04.run())
