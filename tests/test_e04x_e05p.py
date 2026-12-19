"""E04 extension and E05 under the policy (DEV-08, DEV-09)."""
import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


e04 = _load("e04x_t", "experiments/e04_extension_leakage.py")
e05 = _load("e05p_t", "experiments/e05_budgets_under_policy.py")


def test_e04_deterministic_checks_pass():
    r = e04.run()
    assert all(e04.assertions(r).values()), e04.assertions(r)


def test_e04_is_reproducible():
    assert e04.digest(e04.run()) == e04.digest(e04.run())


def test_e04_run1_reproduces_and_fixed_interval_hides_revisions():
    r = e04.run()
    assert r["E04-01"]["reproduces_record"]
    assert r["E04-04"]["fixed_within_limit"]


def test_e05_all_assertions_pass():
    r = e05.run()
    assert all(r[k] for k in ("E05-P1", "E05-P2", "E05-P3", "E05-P4", "E05-P5")), r
