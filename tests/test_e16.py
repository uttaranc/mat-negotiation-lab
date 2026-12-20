"""E16: message protocol, injection drill and term matching (Chapter 6)."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e16_t", ROOT / "experiments" / "e16_protocol.py")
e16 = importlib.util.module_from_spec(spec)
sys.modules["e16_t"] = e16
spec.loader.exec_module(e16)

RESULT = e16.run()


@pytest.mark.parametrize("test_id", [f"E16-{i:02d}" for i in range(1, 16)])
def test_e16(test_id):
    assert RESULT["assertions"][test_id], test_id


def test_e16_chapter_6_cases_under_the_protocol():
    assert RESULT["assertions"]["schedule3"] and RESULT["assertions"]["pellan"]


def test_e16_is_deterministic():
    assert e16.digest(RESULT) == e16.digest(e16.run())
