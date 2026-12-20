"""Audit correction checks A1 to A5 (docs/specs/AUDIT_correction.md)."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("auditc_t", ROOT / "experiments" / "audit_correction.py")
ac = importlib.util.module_from_spec(spec)
sys.modules["auditc_t"] = ac
spec.loader.exec_module(ac)

RESULT = ac.run()


@pytest.mark.parametrize("check", ["A1", "A2", "A3", "A4", "A5"])
def test_audit_correction(check):
    assert RESULT["assertions"][check], (check, RESULT["measurements"])
