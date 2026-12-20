"""E09: emergency stop and recovery (DEV-16; ENG-12, ENG-13)."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e09_t", ROOT / "experiments" / "e09_stop.py")
e09 = importlib.util.module_from_spec(spec)
sys.modules["e09_t"] = e09
spec.loader.exec_module(e09)

RESULT = e09.run()


@pytest.mark.parametrize("test_id", [f"E09-{i:02d}" for i in range(1, 22)])
def test_e09(test_id):
    assert RESULT["assertions"][test_id], test_id


def test_e09_chapter_9_afternoon_under_rebuilt_stop():
    assert RESULT["assertions"]["afternoon"]
    assert RESULT["measurements"]["afternoon"]["missed_hedge_avoided_usd"] == "168000.0000"


def test_e09_is_deterministic():
    assert e09.digest(RESULT) == e09.digest(e09.run())
