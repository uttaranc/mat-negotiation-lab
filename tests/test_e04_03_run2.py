"""E04-03 run 2 (Amendment A1)."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e04r2_t", ROOT / "experiments" / "e04_03_run2_learning.py")
e = importlib.util.module_from_spec(spec)
sys.modules["e04r2_t"] = e
spec.loader.exec_module(e)


def test_run2_is_reproducible_and_covers_ten_agents():
    r = e.run()
    assert e.digest(r) == e.digest(e.run())
    assert [a["margin"] for a in r["agents"]] == list(e.MARGINS) and len(r["agents"]) == 10
