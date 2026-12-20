"""E12 correction checks C1 to C5 (docs/specs/E12_correction.md)."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e12c_t", ROOT / "experiments" / "e12_correction.py")
e12c = importlib.util.module_from_spec(spec)
sys.modules["e12c_t"] = e12c
spec.loader.exec_module(e12c)

RESULT = e12c.run()


@pytest.mark.parametrize("check", ["C1", "C2", "C3", "C4", "C5"])
def test_e12_correction(check):
    assert RESULT["assertions"][check], check


def test_e12_correction_is_deterministic():
    assert e12c.digest(RESULT) == e12c.digest(e12c.run())
