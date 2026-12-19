"""DEV-04 part B: the gate and router read the signed policy (ENG-19; D1, D3; EC-01, EC-02)."""
import unittest

from matlab.approvals import ApprovalRefused
from matlab.budgets import ClearanceRefused
from matlab.core import FakeClock, Token
from matlab.history import DisclosureEvent
from matlab.governed import PolicyOverrideRefused, build_demo, sign_approval, sign_clearance
from matlab.sim.fixtures import block_proposal


class Governed(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.gate, self.channel, self.router, self.history, self.audit, _ = build_demo(self.clock)

    def open(self, nid, lei="CPL-LEI"):
        self.assertEqual(self.gate.open_session(nid, lei, "block", security="XYZ"), Token.PASS)
        self.history.record(nid, DisclosureEvent("first_look_attested", "venue"))

    def decision(self):
        return [e for e in self.audit.entries if e["event"] == "gate_decision"][-1]["data"]

    def test_pb01_rules_come_from_the_signed_policy(self):
        r, p = self.gate.rules, self.gate.bundle.policy
        self.assertEqual((r.standing_approval_max_usd, r.desk_approval_max_usd, r.max_notional_usd),
                         (p.standing_max_cents / 100, p.desk_max_cents / 100, p.risk_max_cents / 100))
        self.assertEqual((r.session_rejection_budget, r.counterparty_rejection_budget), (3, 6))
        loaded = [e for e in self.audit.entries if e["event"] == "policy_loaded"][0]["data"]
        self.assertEqual(loaded["policy_sha256"], p.sha256)

    def test_pb02_policy_values_cannot_be_overridden_in_code(self):
        for field in ("standing_approval_max_usd", "max_notional_usd", "counterparty_rejection_budget"):
            with self.assertRaises(PolicyOverrideRefused):
                build_demo(FakeClock(), **{field: 1})

    def test_pb03_offer_at_ten_million_leaves_one_share_more_waits(self):
        self.open("B1")      # 250,000 x $40 = $10,000,000.00, STANDING
        self.assertEqual(self.channel.propose(block_proposal("B1", shares=250_000)), Token.PASS)
        self.assertEqual(self.router.outbox[-1]["message"]["status"], "OFFER")
        self.open("B2")      # 250,001 x $40 = $10,000,040.00, DESK
        self.assertEqual(self.channel.propose(block_proposal("B2", shares=250_001)), Token.PASS)
        self.assertEqual(self.router.outbox[-1]["message"], self.router.HOLDING)
        d, _, _ = self.router.approval_queue[next(iter(self.router.approval_queue))]
        self.assertEqual(d.tier, "DESK")

    def test_pb04_desk_lead_cannot_clear_risk_and_one_approval_releases_once(self):
        self.open("B3")
        self.channel.propose(block_proposal("B3"))                   # $72M, RISK
        t = next(iter(self.router.approval_queue))
        with self.assertRaises(ApprovalRefused):
            self.router.approve(t, "HL-NF", sign_approval(self.router, "HL-NF", t))
        self.assertIn(t, self.router.approval_queue)
        sig = sign_approval(self.router, "HL-LM", t)
        self.router.approve(t, "HL-LM", sig)
        sent = len(self.router.outbox)
        with self.assertRaises(KeyError):
            self.router.approve(t, "HL-LM", sig)                     # no longer pending
        self.assertEqual(len(self.router.outbox), sent)
        self.assertEqual(self.router.store.release(t)["transmission"], "TRANSMITTED")

    def test_pb05_restriction_after_queueing_is_caught_at_release(self):
        self.open("B4")
        self.channel.propose(block_proposal("B4"))
        t = next(iter(self.router.approval_queue))
        sig = sign_approval(self.router, "HL-LM", t)
        self.gate.eligibility.restricted_securities.add("XYZ")        # restricted after the request
        sent = len(self.router.outbox)
        with self.assertRaises(ApprovalRefused):
            self.router.approve(t, "HL-LM", sig)
        self.assertEqual(len(self.router.outbox), sent)              # nothing left the firm

    def test_pb06_prohibited_size_is_an_internal_fail_and_counts(self):
        self.open("B5")                                               # 2,600,000 x $40 = $104M
        self.assertEqual(self.channel.propose(block_proposal("B5", shares=2_600_000)), Token.FAIL)
        self.assertEqual(self.decision()["reason"], "prohibited")
        self.assertEqual(self.gate.budgets.counts("B5", "CPL-PARENT", self.clock.now()), (1, 1))
        self.assertNotIn("prohibited", str(self.router.outbox).lower())

    def test_pb07_parent_pause_needs_a_signed_desk_lead_review(self):
        for nid, lei in (("C1", "CPL-LEI"), ("C2", "CPL-AFF-LEI"), ("C3", "CPL-LEI")):
            self.open(nid, lei)
            for _ in range(2):
                self.channel.propose(block_proposal(nid, discount=1.9))
        self.assertEqual(self.gate.open_session("C4", "CPL-LEI", "block", security="XYZ"), Token.ESCALATED)
        with self.assertRaises(ClearanceRefused):
            self.gate.clear_counterparty("CPL-PARENT", "desk_head")
        with self.assertRaises(ClearanceRefused):
            self.gate.clear_counterparty("CPL-PARENT", "HL-LM", "RV-1", sign_clearance(self.gate, "HL-LM", "CPL-PARENT", "RV-1"))
        self.gate.clear_counterparty("CPL-PARENT", "HL-NF", "RV-1", sign_clearance(self.gate, "HL-NF", "CPL-PARENT", "RV-1"))
        self.assertEqual(self.gate.open_session("C5", "CPL-LEI", "block", security="XYZ"), Token.PASS)


if __name__ == "__main__":
    unittest.main()
