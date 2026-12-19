"""Output parity (DEV-02): experiments and the demo give identical output under
the frozen baseline module and the modular package, and match the recorded
December 17, 2026 results."""
import contextlib
import io
import runpy
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STEMS = ["e03_history_dependent_valuation", "e04_floor_mapping_leakage", "e05_cross_session_budgets"]


def _run_source(src: str, name: str) -> str:
    buf = io.StringIO()
    namespace = {"__name__": "__main__", "__file__": name}
    with contextlib.redirect_stdout(buf):
        exec(compile(src, name, "exec"), namespace)
    return buf.getvalue()


@pytest.mark.parametrize("stem", STEMS)
def test_experiment_output_matches_record_under_both_implementations(stem):
    src = (ROOT / "experiments" / f"{stem}.py").read_text(encoding="utf-8")
    recorded = (ROOT / "research_results" / f"{stem}_2026-12-17.txt").read_text(encoding="utf-8")
    baseline_out = _run_source(src, stem + ".py")
    modular_out = _run_source(src.replace("from negotiation_gate import", "from matlab import"), stem + ".py")
    assert baseline_out.strip() == recorded.strip()
    assert modular_out == baseline_out


def test_demo_output_identical():
    base = io.StringIO()
    with contextlib.redirect_stdout(base):
        runpy.run_path(str(ROOT / "institutional_gate" / "negotiation_gate.py"), run_name="__main__")
    from matlab.sim import demo
    mod = io.StringIO()
    with contextlib.redirect_stdout(mod):
        demo.main()
    assert mod.getvalue() == base.getvalue()
    assert "HL-SOLE PASS pass 222410.96" in base.getvalue()
    assert "HL-SHOPPED FAIL score_below_minimum 78410.96" in base.getvalue()


def test_every_baseline_name_is_exported_by_the_package():
    import matlab
    import negotiation_gate
    public = {n for n in dir(negotiation_gate) if not n.startswith("_")}
    assert sorted(n for n in public if not hasattr(matlab, n)) == []
