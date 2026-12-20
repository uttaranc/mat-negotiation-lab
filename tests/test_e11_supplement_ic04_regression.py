"""E11 supplement IC-04 addendum: targeted regression checks IC04-A to IC04-E."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("ic04reg_t", ROOT / "experiments" / "e11_supplement_ic04_regression.py")
reg = importlib.util.module_from_spec(spec)
sys.modules["ic04reg_t"] = reg
spec.loader.exec_module(reg)

RESULT = reg.run()


@pytest.mark.parametrize("check", ["IC04-A", "IC04-B", "IC04-C", "IC04-D", "IC04-E", "IC04-F", "IC04-G", "IC04-I", "IC04-J"])
def test_ic04_regression(check):
    assert RESULT["assertions"][check], check


def test_ic04_regression_is_deterministic():
    assert reg.digest(RESULT) == reg.digest(reg.run())
