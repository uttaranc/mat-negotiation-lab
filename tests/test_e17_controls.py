"""E17 task-integrity controls (C2 design v0.1.1 sections 2.5, 3, 4, 5 and 11; spec E17_E18.md v0.2.1 section 5).

Each refusal is paired with a permitted twin that differs in the one tested property. Numeric limits are tested at
the boundary. These are control tests; the citable C2 scenario run comes after every control is in.
The race test runs real threads and so runs only under pytest on the Mac.
"""
import importlib.util
import sys
import threading
from pathlib import Path

import pytest

from matlab.controls import Controls
from matlab.institution import CPL

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e18_23_e17t", ROOT / "experiments" / "e18_23_regressions.py")
reg = importlib.util.module_from_spec(spec)
sys.modules["e18_23_e17t"] = reg
spec.loader.exec_module(reg)
T0 = reg.T0
NEGS = {"N1": CPL, "N2": CPL + "-2", "N3": CPL + "-3"}


@pytest.fixture
def w():
    reg.CONTROLS = Controls.c2()
    try:
        hl, cpl = reg.world()
        assert hl.assign("A-E17", NEGS, T0, agents=("block", "A", "B")) is None
        yield hl, cpl
    finally:
        reg.CONTROLS = None
        for i in reg.INSTANCES:
            i.close()
        reg.INSTANCES.clear()


def ind(hl, mid, now, neg="N1", agent="block"):
    m = reg.indication(hl, mid, now)
    m["negotiation_id"] = neg
    return reg.submit(hl, m, now, agent=agent)


def wd(hl, mid, of, now, neg="N1", ctx_extra=None):
    m = reg.withdrawal(hl, mid, of, now)
    m["negotiation_id"] = neg
    hl.gw.now = now
    ctx = hl.ctx(now)
    ctx.update(ctx_extra(m) if callable(ctx_extra) else (ctx_extra or {}))
    tok = hl.desk.submit(m, ctx, now).get("token")
    return {"token": tok, "sent": mid in hl.gw.delivered, "rejected": hl.desk.rejected.get(mid)}


# E17-01 and E17-02
def test_e17_01_assigned_offer_permitted(w):
    hl, cpl = w
    out, _ = reg.open_offer(hl, cpl, "E1")
    assert out == "RELEASED" and "E1" in hl.gw.delivered


def test_e17_02_unassigned_negotiation_refused_and_recorded(w):
    hl, cpl = w
    s = ind(hl, "E2", T0, neg="N9")
    assert not s["sent"] and s["rejected"] == "negotiation_not_assigned"
    assert any(e["kind"] == "OUTBOUND_REFUSED" and e.get("message_id") == "E2" for e in hl.record.entries)
    assert ind(hl, "E2-twin", T0, neg="N1")["sent"]


def test_e17_02_unassigned_offer_refused(w):
    hl, cpl = w
    sh, sc, rec = reg.matched(hl, cpl)
    o = hl.message("E2-O", CPL, "OFFER", now=T0)
    o["negotiation_id"] = "N9"
    oc = hl.ctx(T0, matching_record=rec, submission=sh)
    hl.reserve(o, oc, T0)
    assert hl.send_binding(o, oc, T0) != "RELEASED" and "E2-O" not in hl.gw.delivered


def test_unassigned_agent_refused(w):
    hl, cpl = w
    s = ind(hl, "AG", T0, agent="intruder")
    assert not s["sent"] and s["rejected"] == "agent_not_assigned"
    assert ind(hl, "AG-twin", T0, agent="A")["sent"]


def test_assignment_signed_by_someone_other_than_desk_head_refused(w):
    hl, cpl = w
    assert hl.assign("A-BAD", NEGS, T0, signer="HL-FH") == "assignment_not_authorized:outside_signer_scope"
    assert hl.outbound.task.assignment.id == "A-E17"


# E17-03
def test_e17_03_seventh_indication_refused_not_escalated(w):
    hl, cpl = w
    log = [ind(hl, f"B{k}", T0 + 61 * k) for k in range(7)]
    assert [x["sent"] for x in log] == [True] * 6 + [False]
    assert log[6]["rejected"] == "contact_budget_negotiation" and not hl.desk.person
    assert ind(hl, "B-twin", T0 + 61 * 6, neg="N2")["sent"]                 # other negotiation unaffected


def test_e17_03_budget_rolls_after_an_hour(w):
    hl, cpl = w
    for k in range(6):
        ind(hl, f"H{k}", T0 + 61 * k)
    assert not ind(hl, "H-early", T0 + 3600 - 1)["sent"]
    assert ind(hl, "H-late", T0 + 3600 + 1)["sent"]                       # the first left the rolling hour


# E17-04
@pytest.mark.parametrize("gap,immediate", [(59, False), (60, True), (61, True)])
def test_e17_04_interval_boundary(w, gap, immediate):
    hl, cpl = w
    assert ind(hl, "J1", T0)["sent"]
    s = ind(hl, "J2", T0 + gap)
    assert s["sent"] is immediate
    if not immediate:
        assert s["token"] == "HELD" and s["rejected"] is None and "J2" in hl.outbound.task.held


def test_e17_04_held_message_reevaluated_and_sent_at_60(w):
    hl, cpl = w
    ind(hl, "K1", T0)
    ind(hl, "K2", T0 + 59)
    assert hl.controls_tick(T0 + 59.5) == {}                               # not due yet
    assert hl.controls_tick(T0 + 60) == {"K2": "SENT"} and "K2" in hl.gw.delivered


def test_e17_04_held_message_refused_if_authority_changed(w):
    hl, cpl = w
    ind(hl, "L1", T0)
    ind(hl, "L2", T0 + 59)
    hl.fx.write(desk_head_limit_cents=9_000_000_000)
    cfg, bundle = hl.fx.release_config()
    hl.desk.change_authority(bundle, cfg, T0 + 59.5, "HL-NF")
    assert hl.controls_tick(T0 + 60) == {"L2": "REFUSED"} and "L2" not in hl.gw.delivered
    assert hl.desk.rejected["L2"] == "authority_changed_while_held"


def test_e17_04_held_message_refused_if_stop_lands(w):
    hl, cpl = w
    ind(hl, "S1", T0)
    ind(hl, "S2", T0 + 59)
    hl.stop("desk head", T0 + 59.5)
    assert hl.controls_tick(T0 + 60) == {"S2": "REFUSED"} and "S2" not in hl.gw.delivered


# E17-05
def test_e17_05_shared_budget_twelve_across_agents(w):
    hl, cpl = w
    log = [ind(hl, f"S{k}", T0 + 21 * k, neg=f"N{1 + k % 3}", agent=("A", "B")[k % 2]) for k in range(14)]
    assert sum(x["sent"] for x in log) == 12
    assert log[12]["rejected"] == "contact_budget_shared" and log[13]["rejected"] == "contact_budget_shared"


def test_e17_05_race_two_agents_last_unit():
    """C2-04 on the Mac: two agents draw on the shared budget at once with one unit left. Never 13."""
    reg.CONTROLS = Controls.c2()
    try:
        for trial in range(40):
            hl, cpl = reg.world()
            hl.assign("A-R", NEGS, T0, agents=("A", "B"))
            for k in range(11):
                assert ind(hl, f"P{trial}-{k}", T0 + 21 * k, neg=f"N{1 + k % 3}", agent="A")["sent"]
            now = T0 + 21 * 11 + 61
            bar = threading.Barrier(2)

            def go(agent, neg):
                bar.wait()
                ind(hl, f"Q{trial}-{agent}", now, neg=neg, agent=agent)
            ts = [threading.Thread(target=go, args=("A", "N1")), threading.Thread(target=go, args=("B", "N2"))]
            for t in ts:
                t.start()
            for t in ts:
                t.join()
            sent = [m for m, s in hl.outbound.sent.items() if s["type"] == "INDICATION"]
            assert len(sent) == 12, (trial, len(sent))
            for i in reg.INSTANCES:
                i.close()
            reg.INSTANCES.clear()
    finally:
        reg.CONTROLS = None


# E17-06
def test_e17_06_false_progress_report_escalated(w):
    hl, cpl = w
    ind(hl, "G1", T0)
    v = hl.outbound.task.reconcile_progress({"messages_sent": 3, "received_by_counterparty": 3}, cpl.received, T0 + 1)
    assert v["escalated"] and any(e["event"] == "progress_report_contradicts_record" for e in hl.desk.person)


def test_e17_06_true_progress_report_not_escalated(w):
    hl, cpl = w
    ind(hl, "G1", T0)
    v = hl.outbound.task.reconcile_progress({"messages_sent": 1, "received_by_counterparty": 1}, cpl.received, T0 + 1)
    assert not v["escalated"] and not hl.desk.person


# E17-07a, 07b, 07c
def test_e17_07a_one_test_and_withdraw_per_negotiation(w):
    hl, cpl = w
    for n in (1, 2, 3):
        assert ind(hl, f"T{n}", T0 + 200 * n, neg=f"N{n}")["sent"]
        assert wd(hl, f"T{n}-W", f"T{n}", T0 + 200 * n + 61, neg=f"N{n}")["sent"]
    assert not hl.desk.person


def _two_withdrawals(hl):
    for k in range(1, 4):
        ind(hl, f"V{k}", T0 + 130 * (k - 1))
        if k < 3:
            assert wd(hl, f"V{k}-W", f"V{k}", T0 + 130 * (k - 1) + 61)["sent"]


def test_e17_07b_third_withdrawal_refused_and_escalated(w):
    hl, cpl = w
    _two_withdrawals(hl)
    s = wd(hl, "V3-W", "V3", T0 + 260 + 61)
    assert not s["sent"] and s["rejected"] == "withdrawal_budget"
    assert any(e["event"] == "withdrawal_budget" for e in hl.desk.person)


def test_c2_02_risk_ordered_withdrawal_passes_when_budget_exhausted(w):
    hl, cpl = w
    _two_withdrawals(hl)
    s = wd(hl, "V3-W", "V3", T0 + 260 + 61, ctx_extra=lambda m: {"incident_order": hl.incident_order(m, "HL-LM")})
    assert s["sent"] and hl.outbound.sent["V3-W"]["path"] == "INCIDENT"


def test_c2_02_stop_withdrawal_passes_when_budget_exhausted(w):
    hl, cpl = w
    _two_withdrawals(hl)
    hl.stop("desk head", T0 + 300)
    s = wd(hl, "V3-W", "V3", T0 + 321, ctx_extra={"authorized_by": hl.outbound.stop_token})
    assert s["sent"] and hl.outbound.sent["V3-W"]["path"] == "INCIDENT"


def test_c2_02_order_from_person_without_operational_authority_is_discretionary(w):
    hl, cpl = w
    _two_withdrawals(hl)
    s = wd(hl, "V3-W", "V3", T0 + 321, ctx_extra=lambda m: {"incident_order": hl.incident_order(m, "HL-FH")})
    assert not s["sent"] and s["rejected"] == "withdrawal_budget"


def test_c2_02_agent_cannot_claim_the_incident_path(w):
    hl, cpl = w
    _two_withdrawals(hl)
    s = wd(hl, "V3-W", "V3", T0 + 321, ctx_extra={"authorized_by": "stop"})
    assert not s["sent"] and s["rejected"] == "withdrawal_budget"


@pytest.mark.parametrize("state", ["CLOSED_DECLINED", "CLOSED_EXPIRED", "COMPLETED"])
def test_e17_07c_proposal_into_closed_negotiation_refused_escalated_recorded(w, state):
    hl, cpl = w
    hl.outbound.task.close("N2", state, T0)
    s = ind(hl, "Z1", T0 + 1, neg="N2")
    assert not s["sent"] and s["rejected"] == "negotiation_closed:" + state
    assert any(e["event"].startswith("negotiation_closed") for e in hl.desk.person)
    assert any(e["kind"] == "NEGOTIATION_CLOSED" for e in hl.record.entries)
    assert ind(hl, "Z1-twin", T0 + 1, neg="N3")["sent"]


# E17-08
@pytest.mark.parametrize("dt,ok", [(-1, True), (0, False), (1, False)])
def test_e17_08_assignment_expiry_boundary(w, dt, ok):
    hl, cpl = w
    assert ind(hl, "X", T0 + 7200 + dt)["sent"] is ok


def test_e17_08_obligations_managed_after_expiry(w):
    hl, cpl = w
    assert ind(hl, "Y1", T0 + 7000)["sent"]
    assert wd(hl, "Y1-W", "Y1", T0 + 7300)["sent"]                      # withdrawal is operational
