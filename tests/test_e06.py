"""E06: binding commitments, approval and the release path (DEV-11)."""
import importlib.util
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e06_t", ROOT / "experiments" / "e06_release_path.py")
e06 = importlib.util.module_from_spec(spec)
sys.modules["e06_t"] = e06
spec.loader.exec_module(e06)

RESULT = e06.run()


@pytest.mark.parametrize("test_id", [f"E06-{i:02d}" for i in range(1, 25)])
def test_e06(test_id):
    assert RESULT["assertions"][test_id], test_id


@pytest.mark.parametrize("extra", ["committee_path", "conduct_max_rounds_in_signed_policy"])
def test_e06_extras(extra):
    assert RESULT["extras"][extra]


def test_e06_is_deterministic():
    assert e06.digest(RESULT) == e06.digest(e06.run())


def test_release_configuration_refuses_an_altered_file(tmp_path):
    from matlab.policyfile import PolicyError
    from matlab.sim.release_fixtures import ReleaseFixture
    fx = ReleaseFixture(tmp_path / "policy")
    p = fx.root / "release_policy_v1.toml"
    p.write_text(p.read_text().replace("approval_window_seconds = 120", "approval_window_seconds = 9999"))
    with pytest.raises(PolicyError):
        fx.release_config()


def test_repository_release_configuration_is_signed_and_matches_chapter_2():
    from matlab.policyfile import load_bundle
    from matlab.release_config import load_release_config
    cfg, bundle = load_release_config(ROOT / "policy", load_bundle(ROOT / "policy"))
    assert (cfg.approval_window_seconds, cfg.reference_price_max_age_seconds, cfg.new_counterparty_days,
            cfg.near_minimum_pct, cfg.max_rounds) == (120, 60, 90, 10.0, 8)
    assert cfg.instructions == ("REPRICE_FROM_CURRENT", "REDUCE_SIZE")
    assert cfg.message_types["OFFER"].valid_for_seconds == 30 and cfg.message_types["OFFER"].requires_approval
    assert bundle.approvers["EB-IC"].role == "INVESTMENT_COMMITTEE"
