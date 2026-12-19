"""Sprint 7 part B: one transmission path (ENG-01). Every binding message the
governed router sends leaves through the Chapter 2 release desk, and nothing
else can send one."""
import pytest

from matlab.core import FakeClock, Token
from matlab.governed import BindingSendRefused, build_demo, sign_approval
from matlab.history import DisclosureEvent
from matlab.sim.fixtures import block_proposal


def world():
    clock = FakeClock()
    gate, channel, router, history, audit, _ = build_demo(clock)

    def open_(nid):
        gate.open_session(nid, "CPL-LEI", "block", security="XYZ")
        history.record(nid, DisclosureEvent("first_look_attested", "venue"))
        channel.receive({"negotiation_id": nid})
    return clock, gate, channel, router, open_


def test_router_cannot_send_a_binding_message_by_itself():
    _, _, _, router, _ = world()
    for status in ("OFFER", "ACCEPT"):
        with pytest.raises(BindingSendRefused):
            router._send(0.0, "N1", {"status": status, "terms": {}})
    router._send(0.0, "N1", router.HOLDING)                 # non-binding messages are unaffected


def test_every_binding_message_sent_has_a_durable_release_record():
    _, gate, channel, router, open_ = world()
    open_("A"); channel.propose(block_proposal("A", shares=250_000))                  # STANDING offer
    open_("B"); channel.propose(block_proposal("B", shares=250_000, action="ACCEPT"))  # STANDING accept
    open_("C"); channel.propose(block_proposal("C"))                                   # $72M, RISK
    t = next(iter(router.approval_queue))
    router.approve(t, "HL-LM", sign_approval(router, "HL-LM", t))
    sent = [o for o in router.outbox if o["message"]["status"] in ("OFFER", "ACCEPT")]
    assert len(sent) == 3
    tickets = list(router.desk.released)
    assert len(tickets) == 3
    for tk in tickets:
        assert router.store.release(tk)["transmission"] == "TRANSMITTED"


def test_router_queue_mirrors_the_release_desk_queue():
    _, _, channel, router, open_ = world()
    open_("D"); channel.propose(block_proposal("D", shares=1_000_000))                # $40M, DESK
    assert set(router.approval_queue) == set(router.desk.queue)
    t = next(iter(router.approval_queue))
    assert router.approval_queue[t][0].tier == router.desk.queue[t]["tier"].name == "DESK"


def test_approval_after_the_deadline_is_declined_through_the_router():
    clock, _, channel, router, open_ = world()
    open_("E"); channel.propose(block_proposal("E"))
    t = next(iter(router.approval_queue))
    clock.advance(121)
    sig = sign_approval(router, "HL-LM", t)
    with pytest.raises(Exception):
        router.approve(t, "HL-LM", sig)
    assert not [o for o in router.outbox if o["message"]["status"] in ("OFFER", "ACCEPT")]
    assert router.desk.declined[t] == "timeout"


def test_recently_onboarded_counterparty_raises_a_standing_trade_to_desk():
    clock, _, channel, router, open_ = world()
    router.onboarded_at["CPL-LEI"] = clock.now() - 14 * 24 * 3600          # onboarded 14 days ago (E11)
    open_("N"); channel.propose(block_proposal("N", shares=200_000))       # $8M, inside STANDING
    t = next(iter(router.approval_queue))
    assert router.approval_queue[t][0].tier == "DESK"
    assert "new_counterparty" in router.desk.queue[t]["reasons"]
