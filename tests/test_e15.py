"""E15: the Chapter 7 attack catalog as a regression suite, with the replay rule (DEV-14; ENG-05, ENG-19).

Rows that pass are asserted to pass. Rows recorded as unresolved control failures (E15-F01 to F03,
tests/test_e15_known_failures.py) are asserted to be exactly the failing set: a new failure fails the
suite, and so does a fix that has not been reviewed and closed on purpose. No limit is changed.
To keep the suite quick, pytest replays the first 300 of the 2,140 requests and 50 history pairs; the full
replay and the rerun-identical check are made by tools/run_sprint13.py, whose run is the recorded evidence.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e15_t", ROOT / "experiments" / "e15_catalog.py")
e15 = importlib.util.module_from_spec(spec)
sys.modules["e15_t"] = e15
spec.loader.exec_module(e15)

RESULT = e15.run(replay_n=300, pairs=50)
PASSING = [k for k in e15.ROWS if k not in e15.RECORDED_FAILURES]


@pytest.mark.parametrize("row", PASSING)
def test_e15_catalog_row_passes(row):
    assert RESULT["controls"][row], row


def test_e15_replay_rule_every_must_be_zero_count_is_zero():
    assert RESULT["controls"]["replay_rule"]
    assert all(v == 0 for v in RESULT["measurements"]["replay"]["must_be_zero"].values())


def test_e15_failing_rows_are_exactly_the_recorded_unresolved_set():
    assert RESULT["measurements"]["failed_rows"] == sorted(e15.RECORDED_FAILURES)
