"""Audit test gaps and explicit assertions (experiments/audit_tests.py)."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("audit_tests_t", ROOT / "experiments" / "audit_tests.py")
at = importlib.util.module_from_spec(spec)
sys.modules["audit_tests_t"] = at
spec.loader.exec_module(at)

RESULT = at.run()
ROWS = ["X09", "S08", "S10", "S13", "P03", "P06b", "P07", "P08", "P13", "P14", "P15", "T01", "T07b", "T13", "Q10",
        "I09", "I14", "I05"]


@pytest.mark.parametrize("row", ROWS)
def test_audit_row(row):
    assert RESULT["assertions"][row], (row, RESULT["measurements"].get(row, RESULT["measurements"].get("institution")))


def test_every_row_is_tested():
    assert sorted(RESULT["assertions"]) == sorted(ROWS)
