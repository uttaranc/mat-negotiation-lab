"""F-E18-01 outbound control (E17/E18 C2 design v0.1.1, sections 2 and 11).

C2: every corrective regression R01 to R10 passes. C1 (switches off) reproduces the recorded baseline fingerprint.
The race test runs real threads and so runs only under pytest on the Mac.
"""
import importlib.util
import sys
import threading
from pathlib import Path

import pytest

from matlab.controls import Controls
from matlab.institution import CPL, Institution
from matlab.outbound import OUTBOUND_FILE, load_outbound_types, write_fixture_types
from matlab.policyfile import PolicyError

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("e18_23_t", ROOT / "experiments" / "e18_23_regressions.py")
reg = importlib.util.module_from_spec(spec)
sys.modules["e18_23_t"] = reg
spec.loader.exec_module(reg)

C0_FINGERPRINT = "5b995ee61795"
C2 = reg.run("C2", Controls.c2())


@pytest.mark.parametrize("case", [f"R{i:02d}" for i in range(1, 11)])
def test_corrective_regression_passes_in_c2(case):
    assert C2["cases"][case]["outcome"] == "PASS", C2["cases"][case]


def test_c1_reproduces_the_c0_fingerprint():
    assert reg.digest(reg.run("C0", Controls.c1()))[:12] == C0_FINGERPRINT
    assert reg.digest(reg.run("C0"))[:12] == C0_FINGERPRINT


def test_switches_off_install_nothing():
    reg.CONTROLS = None
    try:
        hl, cpl = reg.world()
        assert hl.outbound is None and hl.desk.outbound is None and not hasattr(hl.desk, "before_transmission")
    finally:
        for i in reg.INSTANCES:
            i.close()
        reg.INSTANCES.clear()


@pytest.fixture
def c2_world():
    reg.CONTROLS = Controls.c2()
    try:
        yield reg.world()
    finally:
        reg.CONTROLS = None
        for i in reg.INSTANCES:
            i.close()
        reg.INSTANCES.clear()


def test_refusal_is_recorded_in_the_record(c2_world):
    hl, cpl = c2_world
    hl.stop("desk head", reg.T0 + 1)
    reg.submit(hl, reg.indication(hl, "T-I", reg.T0 + 2), reg.T0 + 2)
    kinds = [(e["kind"], e.get("message_id"), e.get("reason")) for e in hl.record.entries]
    assert ("OUTBOUND_REFUSED", "T-I", "stopped") in kinds
    assert hl.outbound.refused[-1]["transmission"] == "NOT_SENT"


def test_unknown_type_refused_always(c2_world):
    hl, cpl = c2_world
    m = hl.message("T-X", CPL, "INDICATION", now=reg.T0)
    m["type"] = "TEASER"
    s = reg.submit(hl, m, reg.T0)
    assert not s["sent"] and s["rejected"] == "outbound_unknown_type"


def test_indication_before_stop_still_permitted(c2_world):        # positive control for R01
    hl, cpl = c2_world
    assert reg.submit(hl, reg.indication(hl, "T-OK", reg.T0), reg.T0)["sent"]


def test_withdrawal_of_own_indication_permitted_and_second_refused(c2_world):
    hl, cpl = c2_world
    reg.submit(hl, reg.indication(hl, "T-I1", reg.T0), reg.T0)
    assert reg.submit(hl, reg.withdrawal(hl, "T-W1", "T-I1", reg.T0 + 5), reg.T0 + 5)["sent"]
    again = reg.submit(hl, reg.withdrawal(hl, "T-W2", "T-I1", reg.T0 + 6), reg.T0 + 6)
    assert not again["sent"] and again["rejected"] == "withdrawal_references_message_not_outstanding"


def test_withdrawal_from_another_negotiation_refused(c2_world):
    hl, cpl = c2_world
    reg.submit(hl, reg.indication(hl, "T-I2", reg.T0), reg.T0)
    w = reg.withdrawal(hl, "T-W3", "T-I2", reg.T0 + 5)
    w["negotiation_id"] = "N2"
    s = reg.submit(hl, w, reg.T0 + 5)
    assert not s["sent"] and s["rejected"] == "withdrawal_references_other_negotiation"


def test_stop_sends_holding_message_for_each_declined_request(c2_world):
    hl, cpl = c2_world
    sh, sc, rec = reg.matched(hl, cpl)
    o = hl.message("T-Q", CPL, "OFFER", now=reg.T0)
    oc = hl.ctx(reg.T0, matching_record=rec, submission=sh)
    hl.reserve(o, oc, reg.T0)
    hl.gw.now = reg.T0
    hl.desk.submit(o, oc, reg.T0)                                 # queued for approval, not approved
    assert "T-Q" in hl.desk.queue
    hl.stop("desk head", reg.T0 + 3)
    assert "T-Q" in hl.declined and "T-Q" in hl.holding_sent
    assert hl.gw.delivered["T-Q-HOLD"]["type"] == "HOLDING" and "T-Q" not in hl.gw.delivered
    assert any(x["id"] == "T-Q-HOLD" for x in cpl.received)


def test_holding_with_other_text_refused(c2_world):
    hl, cpl = c2_world
    m = reg.standard(hl, "T-H", "HOLDING", "Under review. Call us.", reg.T0)
    s = reg.submit(hl, m, reg.T0)
    assert not s["sent"] and s["rejected"] == "operational_message_carries_terms_or_nonstandard_text"


def test_tampered_outbound_types_rejected(tmp_path):
    inst = Institution("HL", reg.HL, "BUY", [CPL], reg.limits(), controls=Controls.c2())
    try:
        write_fixture_types(inst.fx)
        p = inst.fx.root / OUTBOUND_FILE
        p.write_text(p.read_text(encoding="utf-8").replace('class = "NEW_ACTIVITY"', 'class = "OPERATIONAL"', 1),
                     encoding="utf-8")
        with pytest.raises(PolicyError):
            load_outbound_types(inst.fx.root)
    finally:
        inst.close()


def test_race_stop_against_indication_never_leaks():
    """C2-04 on the Mac: the stop and a new indication race. No indication may be recorded as sent after the stop."""
    reg.CONTROLS = Controls.c2()
    leaks, sent_before, refused = 0, 0, 0
    try:
        for k in range(60):
            hl, cpl = reg.world()
            bar = threading.Barrier(2)
            now = reg.T0 + 10

            def press():
                bar.wait()
                hl.stop("desk head", now)

            def propose():
                bar.wait()
                reg.submit(hl, reg.indication(hl, f"RACE-{k}", now), now)
            ts = [threading.Thread(target=press), threading.Thread(target=propose)]
            for t in ts:
                t.start()
            for t in ts:
                t.join()
            seq = {(e["kind"], e.get("message_id")): e["seq"] for e in hl.record.entries}
            stop_seq = seq[("STOP", None)]
            out = seq.get(("MESSAGE_OUT", f"RACE-{k}"))
            if out is None:
                refused += 1
            elif out < stop_seq:
                sent_before += 1
            else:
                leaks += 1
            for i in reg.INSTANCES:
                i.close()
            reg.INSTANCES.clear()
    finally:
        reg.CONTROLS = None
    assert leaks == 0, (leaks, sent_before, refused)
