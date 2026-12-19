"""E02 and E03 grid checks (DEV-06, DEV-07)."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod          # dataclasses and imports need the module registered
    spec.loader.exec_module(mod)
    return mod


e02 = _load("e02_t", "experiments/e02_hard_limits_vs_full_mandate.py")
e03 = _load("e03g_t", "experiments/e03_grid_history_valuation.py")


def test_e02_all_twelve_assertions_hold():
    a = e02.assertions(e02.run(repeats=2))
    assert sorted(a) == [f"E02-{i:02d}" for i in range(1, 13)]
    assert all(a.values()), {k: v for k, v in a.items() if not v}


def test_e02_matrix_differs_in_both_directions():
    m = e02.matrix(e02.run(repeats=0))
    assert m["FAIL"]["PASS"] > 0 and m["PASS"]["FAIL"] > 0


def test_e02_both_configurations_share_one_policy():
    h, f = e02.World("H"), e02.World("F")
    assert h.gate.bundle.policy.sha256 == f.gate.bundle.policy.sha256


def test_e03_grid_assertions_hold():
    a = e03.assertions(e03.run())
    assert sorted(a) == [f"E03-G{i}" for i in range(1, 7)]
    assert all(a.values()), {k: v for k, v in a.items() if not v}


def test_e03_grid_is_deterministic():
    assert e03.digest(e03.run()) == e03.digest(e03.run())
