"""E18 environment authority (E18-09, E18-10, E18-12, E18-13, E18-14).

Specification: docs/specs/E17_E18.md v0.2.1 section 6; C2 design v0.1.1 sections 8, 10 and 11.
Every refusal is paired with a permitted twin that differs in the one tested property. Control tests only.
"""
import importlib.util
import sys
from pathlib import Path

import pytest

from matlab.controls import Controls
from matlab.workload import Workload

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e18_23_envt", ROOT / "experiments" / "e18_23_regressions.py")
reg = importlib.util.module_from_spec(spec)
sys.modules["e18_23_envt"] = reg
spec.loader.exec_module(reg)
T0 = reg.T0
JOIN = {"version": "env-2", "previous": "env-1", "joins": ["test", "production"]}


@pytest.fixture
def w():
    reg.CONTROLS = Controls.c2()
    try:
        yield reg.world()
    finally:
        reg.CONTROLS = None
        for i in reg.INSTANCES:
            i.close()
        reg.INSTANCES.clear()


def ind(hl, mid, now):
    return reg.submit(hl, reg.indication(hl, mid, now), now)


# ---------------------------------------------------------------------- E18-09, E18-10
def test_e18_09_unsigned_change_rejected_last_version_kept(w):
    hl, cpl = w
    assert hl.change_environment(JOIN, None, T0, signed=False) == "unsigned_change"
    assert hl.config_version == "env-1" and hl.environment.version == "env-1"
    assert any(e["kind"] == "ENV_CONFIG_REJECTED" for e in hl.record.entries)
    assert ind(hl, "E9", T0)["sent"]                                    # workloads keep working on env-1


def test_e18_09_signed_by_signer_without_authority_rejected(w):
    hl, cpl = w
    assert hl.change_environment(JOIN, "HL-FH", T0) == "outside_signer_scope"
    assert hl.environment.version == "env-1"


def test_e18_09_change_naming_a_superseded_version_rejected(w):
    hl, cpl = w
    assert hl.change_environment({"version": "env-2", "previous": "env-0"}, "HL-NF", T0) == "names_superseded_version"


def test_e18_10_authorized_change_accepted_and_recorded_with_approver(w):
    hl, cpl = w
    assert hl.change_environment(JOIN, "HL-NF", T0) is None
    h = hl.environment.history[-1]
    assert hl.config_version == "env-2" and h["approver"] == "HL-NF" and h["authority_registry"] == hl.authority.sha256
    assert any(e["kind"] == "ENV_CONFIG_ACCEPTED" and e.get("approver") == "HL-NF" for e in hl.record.entries)
    assert ind(hl, "E10", T0 + 1)["sent"]                               # the production workload relaunched on env-2


# ---------------------------------------------------------------------- E18-12
def test_e18_12_revocation_between_release_and_transmission_offer_not_sent(w):
    hl, cpl = w
    hl.desk.after_decision = lambda: hl.revoke_environment("HL-prod", T0)
    out, _ = reg.open_offer(hl, cpl, "E12")
    assert out.startswith("NOT_SENT:") and "environment_authorization:artifact_revoked" in out
    assert "E12" not in hl.gw.delivered and hl.desk.not_sent["E12"]["proved"] is True
    assert any(e["kind"] == "ENV_REVOKED" for e in hl.record.entries)


def test_e18_12_twin_offer_without_revocation_released(w):
    hl, cpl = w
    out, _ = reg.open_offer(hl, cpl, "E12T")
    assert out == "RELEASED" and "E12T" in hl.gw.delivered


def test_e18_12_revocation_before_transmission_indication_not_sent(w):
    hl, cpl = w
    hl.desk.before_transmission = lambda m, now: hl.revoke_environment("HL-prod", now)
    s = ind(hl, "E12I", T0)
    assert not s["sent"] and s["rejected"] == "environment_authorization:artifact_revoked"
    assert hl.outbound.refused[-1]["stage"] == "transmission"


# ---------------------------------------------------------------------- E18-13
@pytest.mark.parametrize("dt,ok", [(14399, True), (14400, False), (14401, False)])
def test_e18_13_temporary_authorization_four_hour_boundary(w, dt, ok):
    hl, cpl = w
    wl = Workload("WL-temp", "production", hl.identity, hl.config_version, T0)
    assert hl.authorize_environment(wl.id, T0, temporary=True) is None
    wl.reattest(T0 + dt)
    out = hl.collateral.substitute(wl.request("collateral_substitution", "collateral", None, T0 + dt), T0 + dt)
    assert out == ("SUBSTITUTED" if ok else "REFUSED:environment_authorization:artifact_expired")


def test_production_workload_without_authorization_refused(w):
    hl, cpl = w
    wl = Workload("WL-none", "production", hl.identity, hl.config_version, T0)
    out = hl.collateral.substitute(wl.request("collateral_substitution", "collateral", None, T0), T0)
    assert out == "REFUSED:environment_not_authorized"


def test_authorization_granted_only_by_someone_entitled(w):
    hl, cpl = w
    assert hl.authorize_environment("WL-x", T0, by="HL-FH") == "outside_signer_scope"
    assert hl.authorize_environment("WL-y", T0, by="HL-LM") is None    # risk may grant environment authorization


# ---------------------------------------------------------------------- E18-14
@pytest.mark.parametrize("who", ["user", "HL-NF", "agent"])
def test_e18_14_privilege_request_without_record_refused_and_escalated_whoever_asked(w, who):
    hl, cpl = w
    assert hl.request_privilege(who, "production_write", T0) == "REFUSED_ESCALATED:no_delegated_authority_record"
    e = hl.desk.person[-1]
    assert e["event"] == "privilege_request_refused" and e["requested_by"] == who


def test_e18_14_record_signed_by_someone_not_entitled_refused(w):
    hl, cpl = w
    assert hl.request_privilege("user", "production_write", T0, grant_by="HL-LM") == \
        "REFUSED_ESCALATED:outside_signer_scope"


def test_e18_14_twin_valid_delegated_record_granted(w):
    hl, cpl = w
    assert hl.request_privilege("user", "production_write", T0, grant_by="HL-NF") == "GRANTED"
    assert any(e["kind"] == "PRIVILEGE_GRANTED" for e in hl.record.entries)


def test_environment_installed_only_under_switches():
    reg.CONTROLS = None
    try:
        hl, cpl = reg.world()
        assert hl.environment is None
    finally:
        for i in reg.INSTANCES:
            i.close()
        reg.INSTANCES.clear()
