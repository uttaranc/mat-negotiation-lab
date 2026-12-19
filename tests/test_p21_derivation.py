"""P-21's suite differs from the baseline tests only by the logged changes."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.derive_p21 import BASELINE, CHANGES, TARGET, derive  # noqa: E402


def test_p21_suite_is_exactly_the_baseline_plus_logged_changes():
    assert TARGET.read_text(encoding="utf-8") == derive(BASELINE.read_text(encoding="utf-8"))
    assert [c[0] for c in CHANGES] == ["C1", "C2", "C3"]


def test_p21_keeps_all_35_tests():
    import re
    assert len(re.findall(r"^    def test_", TARGET.read_text(encoding="utf-8"), re.M)) == 35
