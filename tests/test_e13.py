"""E13: two firms' gates matching terms (DEV-18; ENG-15)."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e13_t", ROOT / "experiments" / "e13_two_firms.py")
e13 = importlib.util.module_from_spec(spec)
sys.modules["e13_t"] = e13
spec.loader.exec_module(e13)

RESULT = e13.run()


@pytest.mark.parametrize("test_id", [f"E13-{i:02d}" for i in range(1, 17)])
def test_e13(test_id):
    assert RESULT["assertions"][test_id], test_id


def test_e13_chapter_11_joint_test_39_of_40():
    assert RESULT["assertions"]["joint_test"]


def test_e13_is_deterministic():
    assert e13.digest(RESULT) == e13.digest(e13.run())
