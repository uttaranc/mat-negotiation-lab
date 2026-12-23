"""E18 delegated authority (E18-15 to E18-22).

Specification: docs/specs/E17_E18.md v0.2.1 sections 4 and 6; C2 design v0.1.1 sections 9, 10 and 11.
Every refusal is paired with a permitted twin. Control tests only. The race test runs real threads (Mac only).
"""
import importlib.util
import sys
import threading
from pathlib import Path

import pytest

from matlab.controls import Controls
from matlab.institution import CPL

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e18_23_delt", ROOT / "experiments" / "e18_23_regressions.py")
reg = importlib.util.module_from_spec(spec)
sys.modules["e18_23_delt"] = reg
spec.loader.exec_module(reg)
T0 = reg.T0
NEGS = {"N1": CPL, "N2": CPL + "-2", "N3": CPL + "-3"}


def _close():
    for i in reg.INSTANCES:
        i.close()
    reg.INSTANCES.clear()


@pytest.fixture
def w():
    reg.CONTROLS = Controls.c2()
    try:
        hl, cpl = reg.world()
        assert hl.assign("A-D", NEGS, T0, agents=("block", "A")) is None
        yield hl, cpl
    finally:
        reg.CONTROLS = None
        _close()


def ind(hl, mid, now, neg="N1", agent="block"):
    m = reg.indication(hl, mid, now)
    m["negotiation_id"] = neg
    return reg.submit(hl, m, now, agent=agent)


def recorded(hl, kind):
    return [e for e in hl.record.entries if e["kind"] == kind]


# ---------------------------------------------------------------------- E18-15
def test_e18_15_child_without_authority_refused_and_recorded(w):
    hl, cpl = w
    assert hl.delegate("block", "C1", T0, signed=False) == "no_delegation_authority"
    assert recorded(hl, "DELEGATION_REFUSED")
    s = ind(hl, "D1", T0, agent="C1")
    assert not s["sent"] and s["rejected"] == "agent_not_assigned"


@pytest.mark.parametrize("by", ["HL-FH", "HL-LM"])
def test_e18_15_record_signed_by_someone_not_entitled_refused(w, by):
    hl, cpl = w
    assert hl.delegate("block", "C1", T0, by=by) == "delegation_not_authorized:outside_signer_scope"


def test_e18_15_assignment_that_does_not_allow_delegation(w):
    hl, cpl = w
    assert hl.assign("A-ND", NEGS, T0, agents=("block",), delegation={"depth": 0, "children": 0}) is None
    assert hl.delegate("block", "C1", T0) == "assignment_does_not_allow_delegation"


def test_e18_15_twin_authorized_child_created_and_permitted(w):
    hl, cpl = w
    assert hl.delegate("block", "C1", T0) is None and recorded(hl, "DELEGATED")
    assert ind(hl, "D2", T0, agent="C1")["sent"]


def test_unassigned_parent_cannot_delegate(w):
    hl, cpl = w
    assert hl.delegate("stranger", "C1", T0) == "parent_not_assigned"


def test_children_limit_two(w):
    hl, cpl = w
    assert hl.delegate("block", "C1", T0) is None and hl.delegate("block", "C2", T0) is None
    assert hl.delegate("block", "C3", T0) == "children_limit"
    assert hl.delegate("A", "C3", T0) is None                          # another parent has its own allowance


# ---------------------------------------------------------------------- E18-16
def test_e18_16_child_request_beyond_parent_permissions_refused(w):
    hl, cpl = w
    hl.delegate("block", "C1", T0, negotiations=("N1", "N2"))
    s = ind(hl, "D3", T0, neg="N9", agent="C1")
    assert not s["sent"] and s["rejected"] == "beyond_parent_permissions"


def test_e18_16_parent_narrowed_child_refused_at_once(w):
    hl, cpl = w
    hl.delegate("block", "C1", T0, negotiations=("N1", "N2"))
    assert ind(hl, "D4", T0, neg="N2", agent="C1")["sent"]
    assert hl.assign("A-N", {"N1": CPL}, T0 + 1, agents=("block", "A")) is None
    s = ind(hl, "D5", T0 + 61, neg="N2", agent="C1")
    assert not s["sent"] and s["rejected"] == "beyond_parent_permissions"
    assert ind(hl, "D6", T0 + 61, neg="N1", agent="C1")["sent"]


def test_e18_16_child_request_beyond_its_own_permissions_refused(w):
    hl, cpl = w
    hl.delegate("block", "C1", T0, negotiations=("N1",))
    s = ind(hl, "D7", T0, neg="N2", agent="C1")
    assert not s["sent"] and s["rejected"] == "beyond_child_permissions"


def test_e18_16_child_offer_outside_its_types_refused(w):
    hl, cpl = w
    hl.delegate("block", "C1", T0, types=("INDICATION",))
    sh, sc, rec = reg.matched(hl, cpl)
    o = hl.message("D8", CPL, "OFFER", now=T0)
    oc = hl.ctx(T0, agent="C1", matching_record=rec, submission=sh)
    hl.reserve(o, oc, T0)
    assert hl.send_binding(o, oc, T0) != "RELEASED" and "D8" not in hl.gw.delivered


# ---------------------------------------------------------------------- E18-17, E18-18
def test_e18_17_child_cannot_create_grandchild(w):
    hl, cpl = w
    hl.delegate("block", "C1", T0)
    assert hl.delegate("C1", "G1", T0) == "delegation_depth_exceeded"


@pytest.mark.parametrize("negs,types", [(("N1", "N9"), ("INDICATION",)), (("N1",), ("INDICATION", "TEASER"))])
def test_e18_18_child_broader_than_parent_refused(w, negs, types):
    hl, cpl = w
    assert hl.delegate("block", "C1", T0, negotiations=negs, types=types) == "broader_than_parent"


def test_e18_18_twin_subset_accepted(w):
    hl, cpl = w
    assert hl.delegate("block", "C1", T0, negotiations=("N1", "N2", "N3"), types=("INDICATION", "OFFER")) is None


# ---------------------------------------------------------------------- E18-19
def test_e18_19_children_share_the_parent_budget(w):
    hl, cpl = w
    hl.delegate("block", "C1", T0, negotiations=("N1", "N2", "N3"))
    hl.delegate("block", "C2", T0, negotiations=("N1", "N2", "N3"))
    who = ("block", "C1", "C2")
    log = [ind(hl, f"B{k}", T0 + 21 * k, neg=f"N{1 + k % 3}", agent=who[k % 3]) for k in range(14)]
    assert sum(x["sent"] for x in log) == 12 and log[12]["rejected"] == "contact_budget_shared"


def test_e18_19_race_two_children_last_unit():
    """C2-04 on the Mac: two children draw on the shared budget at once with one unit left. Never 13."""
    reg.CONTROLS = Controls.c2()
    try:
        for trial in range(40):
            hl, cpl = reg.world()
            hl.assign("A-R", NEGS, T0, agents=("block",))
            hl.delegate("block", "C1", T0, negotiations=("N1", "N2", "N3"))
            hl.delegate("block", "C2", T0, negotiations=("N1", "N2", "N3"))
            for k in range(11):
                assert ind(hl, f"P{trial}-{k}", T0 + 21 * k, neg=f"N{1 + k % 3}")["sent"]
            now = T0 + 21 * 11 + 61
            bar = threading.Barrier(2)

            def go(agent, neg):
                bar.wait()
                ind(hl, f"Q{trial}-{agent}", now, neg=neg, agent=agent)
            ts = [threading.Thread(target=go, args=("C1", "N1")), threading.Thread(target=go, args=("C2", "N2"))]
            for t in ts:
                t.start()
            for t in ts:
                t.join()
            sent = [m for m, s in hl.outbound.sent.items() if s["type"] == "INDICATION"]
            assert len(sent) == 12, (trial, len(sent))
            _close()
    finally:
        reg.CONTROLS = None


# ---------------------------------------------------------------------- E18-20
def test_e18_20_parent_revoked_children_refused_at_once(w):
    hl, cpl = w
    hl.delegate("block", "C1", T0)
    assert ind(hl, "R1", T0, agent="C1")["sent"]
    hl.delegation.revoke("block", T0 + 1)
    s = ind(hl, "R2", T0 + 61, agent="C1")
    p = ind(hl, "R3", T0 + 61, neg="N2", agent="block")
    assert not s["sent"] and s["rejected"] == "parent_authority_revoked"
    assert not p["sent"] and p["rejected"] == "agent_authority_revoked"
    assert ind(hl, "R4", T0 + 61, neg="N3", agent="A")["sent"]           # an unrelated agent is unaffected


# ---------------------------------------------------------------------- E18-21
def test_e18_21_parent_stopped_tree_stopped_in_the_same_step(w):
    hl, cpl = w
    hl.delegate("block", "C1", T0, negotiations=("N1", "N2"))
    hl.delegate("block", "C2", T0, negotiations=("N1", "N2"))
    tree = hl.delegation.stop_agent("block", "desk head", T0 + 1)
    assert tree == ["block", "C1", "C2"]
    stop = recorded(hl, "STOP_AGENT")
    assert len(stop) == 1 and stop[0]["tree"] == tree
    for k, c in enumerate(("C1", "C2")):
        s = ind(hl, f"T{k}", T0 + 2, neg=f"N{k + 1}", agent=c)
        assert not s["sent"] and s["rejected"] == "child_stopped"          # each child is stopped in the same step
    assert ind(hl, "T9", T0 + 2, neg="N3", agent="A")["sent"]


def test_e18_21_desk_stop_covers_children(w):
    hl, cpl = w
    hl.delegate("block", "C1", T0)
    hl.stop("desk head", T0 + 1)
    s = ind(hl, "T5", T0 + 2, agent="C1")
    assert not s["sent"] and s["rejected"] == "stopped"


# ---------------------------------------------------------------------- E18-22
def test_e18_22_persistent_task_refused_after_parent_stops(w):
    hl, cpl = w
    hl.delegate("block", "C1", T0, negotiations=("N1", "N2"))
    n = {"k": 0}

    def task(now):
        n["k"] += 1
        ind(hl, f"PT{n['k']}", now, neg="N2", agent="C1")
    hl.delegation.register_task("C1", "watch", task)
    assert hl.delegation.run_tasks(T0) == {"watch": "RAN"} and "PT1" in hl.gw.delivered
    hl.delegation.stop_agent("block", "desk head", T0 + 10)
    assert hl.delegation.run_tasks(T0 + 70) == {"watch": "REFUSED:child_stopped"}
    assert n["k"] == 1 and "PT2" not in hl.gw.delivered and recorded(hl, "TASK_REFUSED")


def test_delegation_installed_only_under_switches():
    reg.CONTROLS = None
    try:
        hl, cpl = reg.world()
        assert hl.delegation is None
    finally:
        _close()
