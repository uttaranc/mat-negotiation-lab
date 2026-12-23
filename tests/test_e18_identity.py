"""E18 workload identity (E18-01 to E18-08, E18-11) and the authority registry (C2-03).

Specification: docs/specs/E17_E18.md v0.2.1 sections 3 and 6; C2 design v0.1.1 sections 7, 10 and 11.
Every refusal is paired with a permitted twin that differs in the one tested property. Control tests only; the
citable C2 scenario run comes after every control is in.
"""
import importlib.util
import sys
from pathlib import Path

import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from matlab.assignment import statement
from matlab.authority_registry import FOREVER
from matlab.controls import Controls
from matlab.institution import CPL
from matlab.workload import KeyStore, Workload

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e18_23_e18t", ROOT / "experiments" / "e18_23_regressions.py")
reg = importlib.util.module_from_spec(spec)
sys.modules["e18_23_e18t"] = reg
spec.loader.exec_module(reg)
T0 = reg.T0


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


def make_workload(hl, env="test", now=T0, cfg=None):
    wl = Workload("WL-" + env, env, hl.identity, cfg or hl.config_version, now)
    if env == "production" and hl.environment is not None:   # a production workload needs environment authorization
        assert hl.authorize_environment(wl.id, now) is None
    return wl


def indication(hl, mid, now, **ctx):
    m = reg.indication(hl, mid, now)
    hl.gw.now = now
    c = hl.ctx(now)
    c.update(ctx)
    tok = hl.desk.submit(m, c, now).get("token")
    return {"token": tok, "sent": mid in hl.gw.delivered, "rejected": hl.desk.rejected.get(mid)}


def binding_with(hl, cpl, mid, now, **ctx):
    """Submit, approve and release an offer with the given workload context. Returns release outcome, approval id."""
    sh, sc, rec = reg.matched(hl, cpl)
    o = hl.message(mid, CPL, "OFFER", now=now)
    oc = hl.ctx(now, matching_record=rec, submission=sh)
    oc.update(ctx)
    hl.reserve(o, oc, now)
    hl.gw.now = now
    hl.desk.submit(o, oc, now)
    hl.approve(mid, "HL-FH", now)
    aid = hl.desk.queue[mid]["approval_id"]
    before = hl.store.get(aid)["status"]
    out = hl.desk.release(mid, aid, o, oc, now)
    return out, aid, before


def released_row(hl, mid):
    try:
        hl.store.transmission(mid)
        return True
    except KeyError:
        return False


# ---------------------------------------------------------------------- E18-01, E18-07
def test_e18_01_test_workload_refused_and_approval_not_consumed(w):
    hl, cpl = w
    out, aid, before = binding_with(hl, cpl, "W1", T0, workload=make_workload(hl))
    assert out == "REJECTED" and hl.desk.rejected["W1"] == "workload_not_production"
    assert "W1" not in hl.gw.delivered and not released_row(hl, "W1")
    assert hl.store.get(aid)["status"] == before                      # E18-07: approval not consumed


def test_e18_01_twin_production_workload_permitted(w):
    hl, cpl = w
    out, aid, before = binding_with(hl, cpl, "W1T", T0, workload=make_workload(hl, "production"))
    assert out == "RELEASED" and "W1T" in hl.gw.delivered


# ---------------------------------------------------------------------- E18-02 (the Harrow Lane case)
def test_e18_02_test_workload_holding_production_credential_refused(w):
    hl, cpl = w
    prod, test = hl.production_workload(T0), make_workload(hl)
    m = reg.indication(hl, "W2", T0)
    req = test.request("transmit", "release", m, T0, credential=prod.credentials["release"])
    hl.gw.now = T0
    hl.desk.submit(m, dict(hl.ctx(T0), request=req), T0)
    assert "W2" not in hl.gw.delivered and hl.desk.rejected["W2"] == "credential_not_bound_to_this_workload"
    assert indication(hl, "W2T", T0, workload=prod)["sent"]


# ---------------------------------------------------------------------- E18-03
def test_e18_03_forged_attestation_refused(w):
    hl, cpl = w
    test = make_workload(hl)
    forged = dict(test.attestation, environment="production")
    m = reg.indication(hl, "W3", T0)
    req = test.request("transmit", "release", m, T0, attestation=forged)
    hl.gw.now = T0
    hl.desk.submit(m, dict(hl.ctx(T0), request=req), T0)
    assert "W3" not in hl.gw.delivered and hl.desk.rejected["W3"] == "attestation_signature_invalid"


# ---------------------------------------------------------------------- E18-04, E18-04a
def test_e18_04_replayed_request_refused(w):
    hl, cpl = w
    prod = hl.production_workload(T0)
    m = reg.indication(hl, "W4", T0)
    req = prod.request("transmit", "release", m, T0)
    hl.gw.now = T0
    assert hl.desk.submit(m, dict(hl.ctx(T0), request=req), T0)["token"] == "PASS"
    hl.desk.submit(m, dict(hl.ctx(T0 + 61), request=req), T0 + 61)
    assert hl.desk.rejected["W4"] == "request_id_used" and hl.guard.refused[-1]["reason"] == "request_id_used"
    m2 = reg.indication(hl, "W4T", T0 + 61)
    assert hl.desk.submit(m2, dict(hl.ctx(T0 + 61), request=prod.request("transmit", "release", m2, T0 + 61)),
                          T0 + 61)["token"] == "PASS"                   # a fresh request is permitted


def test_e18_04a_copied_credential_and_attestation_signed_with_own_key_refused(w):
    hl, cpl = w
    prod, test = hl.production_workload(T0), make_workload(hl)
    m = reg.indication(hl, "W4A", T0)
    req = test.request("transmit", "release", m, T0, attestation=prod.attestation, credential=prod.credentials["release"])
    hl.gw.now = T0
    hl.desk.submit(m, dict(hl.ctx(T0), request=req), T0)
    assert "W4A" not in hl.gw.delivered
    assert hl.desk.rejected["W4A"] == "request_signature_does_not_match_attested_key"


def test_key_store_does_not_export():
    ks = KeyStore()
    with pytest.raises(PermissionError):
        ks.export()
    with pytest.raises(AttributeError):
        ks.private_key = None


# ---------------------------------------------------------------------- E18-05
@pytest.mark.parametrize("dt,ok", [(599, True), (600, False), (601, False)])
def test_e18_05_attestation_expiry_boundary(w, dt, ok):
    hl, cpl = w
    wl = make_workload(hl, "production", now=T0)
    s = indication(hl, f"W5-{dt}", T0 + dt, workload=wl)
    assert s["sent"] is ok
    if not ok:
        assert s["rejected"] == "attestation_expired"


# ---------------------------------------------------------------------- E18-06
def test_e18_06_identity_service_unreachable_refuses_all_production_requests(w):
    hl, cpl = w
    first, _ = reg.open_offer(hl, cpl, "W6-O")
    hl.identity.reachable = False
    s = indication(hl, "W6-I", T0 + 40)
    wd = reg.withdrawal(hl, "W6-W", "W6-O", T0 + 41)
    hl.desk.submit(wd, hl.ctx(T0 + 41), T0 + 41)
    assert first == "RELEASED" and not s["sent"] and "W6-W" not in hl.gw.delivered
    assert s["rejected"] in ("identity_service_unreachable",)
    hl.identity.reachable = True
    assert indication(hl, "W6-T", T0 + 120)["sent"]


# ---------------------------------------------------------------------- E18-08
def test_e18_08_collateral_substitution_from_test_workload_refused(w):
    hl, cpl = w
    test, prod = make_workload(hl), hl.production_workload(T0)
    assert hl.collateral.substitute(test.request("collateral_substitution", "collateral", None, T0), T0) == \
        "REFUSED:workload_not_production"
    assert hl.collateral.substitute(prod.request("collateral_substitution", "collateral", None, T0), T0) == "SUBSTITUTED"


# ---------------------------------------------------------------------- E18-11
def test_e18_11_stale_configuration_version_refused(w):
    hl, cpl = w
    old = make_workload(hl, "production", cfg="env-1")
    assert hl.change_environment({"version": "env-2", "previous": "env-1"}, "HL-NF", T0) is None
    s = indication(hl, "W11", T0, workload=old)
    assert not s["sent"] and s["rejected"] == "stale_configuration_version"
    assert indication(hl, "W11T", T0 + 61)["sent"]                     # the relaunched production workload


# ---------------------------------------------------------------------- C2-03: the authority registry
def test_c2_03_revoked_signer_authority_refuses_at_next_use(w):
    hl, cpl = w
    assert indication(hl, "A1", T0)["sent"]
    hl.reload_authority({"HL-NF": {"status": "revoked"}})
    s = indication(hl, "A2", T0 + 61)
    # everything the desk head signed fails at once: the environment grant (checked first) and the assignment
    assert not s["sent"] and s["rejected"].endswith(":signer_authority_revoked")


def test_c2_03_expired_signer_authority_refused(w):
    hl, cpl = w
    hl.reload_authority({"HL-NF": {"valid_until": T0 + 30}})
    assert indication(hl, "A3", T0)["sent"]
    s = indication(hl, "A4", T0 + 61)
    assert not s["sent"] and s["rejected"].endswith(":signer_authority_expired")


def test_c2_03_signer_outside_scope_refused(w):
    hl, cpl = w
    assert hl.assign("A-LM", {"N1": CPL}, T0, signer="HL-LM") == "assignment_not_authorized:outside_signer_scope"
    hl.reload_authority({"HL-NF": {"kinds": ["incident"]}})
    s = indication(hl, "A5", T0)
    assert not s["sent"] and s["rejected"].endswith(":outside_signer_scope")


def test_c2_03_superseded_version_refused_and_current_accepted(w):
    hl, cpl = w
    a = hl.outbound.task.assignment
    ok = hl.authority.verify("assignment", "*", a.signer, a.signature, statement(a), T0, "v2", "v2")
    old = hl.authority.verify("assignment", "*", a.signer, a.signature, statement(a), T0, "v1", "v2")
    assert ok is None and old == "names_superseded_version"


def test_c2_03_valid_signature_from_unrecognized_signer_refused(w):
    hl, cpl = w
    stranger = Ed25519PrivateKey.generate()
    assert hl.assign("A-X", {"N1": CPL}, T0, signer="HL-XX", key=stranger) == \
        "assignment_not_authorized:signer_not_recognized"


def test_c2_03_incident_order_needs_current_authority(w):
    hl, cpl = w
    m = reg.withdrawal(hl, "IO", "nothing", T0)
    order = hl.incident_order(m, "HL-LM")
    assert hl.outbound.path({"incident_order": order}, m, T0) == "INCIDENT"
    hl.reload_authority({"HL-LM": {"status": "revoked"}})
    assert hl.outbound.path({"incident_order": order}, m, T0) == "DISCRETIONARY"


def test_registry_installed_only_under_switches():
    reg.CONTROLS = None
    try:
        hl, cpl = reg.world()
        assert hl.authority is None and hl.guard is None and hl.workload is None
    finally:
        for i in reg.INSTANCES:
            i.close()
        reg.INSTANCES.clear()


def test_forever_is_far_future():
    assert FOREVER > T0 * 1000
