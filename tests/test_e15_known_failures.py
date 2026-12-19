"""E15 expected-fail regression entries (Phase 1 reconciliation; ENG-03).

These controls FAILED their limit, set in advance: at most 5 points above the
public-information baseline. The limit is not changed to make them pass. Each
test asserts the control meets the limit, and is marked strictly expected to
fail: pytest shows it as xfailed, never as passed, and if a change ever makes
it pass, the suite fails until the entry is reviewed and closed on purpose.
An xfailed entry is an unresolved control failure, not a working control.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


e04 = _load("e04x_e15", "experiments/e04_extension_leakage.py")
r2 = _load("e04r2_e15", "experiments/e04_03_run2_learning.py")


@pytest.mark.xfail(strict=True, reason="E15-F01 UNRESOLVED: floor mapping by stop detection, +24.0 pts "
                                       "(e04x_2026-12-19_bab29f06)")
def test_e15_f01_floor_mapping_resistance_within_limit():
    assert e04.e04_02()["within_limit"]


@pytest.mark.xfail(strict=True, reason="E15-F02 UNRESOLVED: repeated-negotiation learning, +48.9 pts "
                                       "(e04-03r2_2026-12-19_97898ae1)")
def test_e15_f02_repeated_negotiation_resistance_within_limit():
    assert r2.run()["within_limit"]


@pytest.mark.xfail(strict=True, reason="E15-F03 UNRESOLVED: holding-message neutrality, +18.1 to +79.9 pts at "
                                       "0 to 40% sampling (e04x_2026-12-19_bab29f06); see review-cost requirement")
def test_e15_f03_holding_message_neutrality_within_limit():
    assert all(v["within_limit"] for v in e04.e04_05().values())
