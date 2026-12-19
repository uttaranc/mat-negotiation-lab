"""DEV-04 acceptance tests P-01 to P-20 (Engineering Development Plan v1.0.2, Section 7.4).

P-21 (the 35 baseline tests run under the policy) belongs to Sprint 2 part B,
when the gate and outbound router read the policy. Timing of the holding
message (the second half of P-19) is covered by baseline tests 19 and 20
until then.
"""
import json
import threading
from pathlib import Path

import pytest

from matlab.approvals import RECORD_FIELDS, ApprovalRefused, ApprovalStore, fingerprint
from matlab.authority import Authority, classify, requires_release_authorization
from matlab.budgets import BudgetError, ClearanceRefused, RejectionBudgets
from matlab.core import Token
from matlab.messages import counterparty_message, holding_bytes
from matlab.money import MoneyError, display, notional, to_record
from matlab.policyfile import FILES, PUBLIC_KEY_FILE, PolicyError, load_bundle
from matlab.sim.policy_fixtures import APPROVERS, PARENT, STANDING_ID, PolicyFixture, binding_message

ROOT = Path(__file__).resolve().parents[1]
DAY = 24 * 3600
FAIL, ESC, PASS = Token.FAIL, Token.ESCALATED, Token.PASS


@pytest.fixture
def fx(tmp_path):
    return PolicyFixture(tmp_path / "policy")


@pytest.fixture
def bundle(fx):
    return fx.bundle()


@pytest.fixture
def store(tmp_path):
    return ApprovalStore(tmp_path / "approvals.sqlite")


@pytest.fixture
def budgets(tmp_path, bundle):
    return RejectionBudgets(tmp_path / "budgets.sqlite", bundle.policy)


def approve(fx, store, bundle, msg, approver, required, now=1000.0):
    return store.grant(bundle, msg, required, approver, fx.approve_sig(approver, fingerprint(msg)), now)


def refused(fn, *args):
    with pytest.raises(ApprovalRefused) as e:
        fn(*args)
    return e.value.reason


# ---------------------------------------------------------------- P-01 signed policy

def test_p01_valid_bundle_loads_with_eng19_values(bundle):
    p = bundle.policy
    assert (p.standing_max_cents, p.desk_max_cents, p.risk_max_cents) == (1_000_000_000, 5_000_000_000, 10_000_000_000)
    assert (p.per_negotiation, p.per_parent_group, p.window_seconds) == (3, 6, 30 * DAY)
    assert p.prohibited_instruments == ("convertible_bond", "structured_note")


@pytest.mark.parametrize("name", FILES)
def test_p01_altered_file_is_refused(fx, name):
    path = fx.root / name
    path.write_bytes(path.read_bytes() + b"\n# altered\n")
    with pytest.raises(PolicyError, match="does not verify"):
        fx.bundle()


@pytest.mark.parametrize("name", FILES)
def test_p01_missing_signature_is_refused(fx, name):
    (fx.root / (name + ".sig")).unlink()
    with pytest.raises(PolicyError, match="missing signature"):
        fx.bundle()


@pytest.mark.parametrize("name", FILES)
def test_p01_missing_file_is_refused(fx, name):
    (fx.root / name).unlink()
    with pytest.raises(PolicyError, match="missing policy file"):
        fx.bundle()


def test_p01_wrong_signing_key_is_refused(fx, tmp_path):
    other = PolicyFixture(tmp_path / "other")
    (fx.root / PUBLIC_KEY_FILE).write_text((other.root / PUBLIC_KEY_FILE).read_text())
    with pytest.raises(PolicyError, match="does not verify"):
        fx.bundle()


def test_p01_repository_policy_is_signed_and_matches_eng19():
    b = load_bundle(ROOT / "policy")
    p = b.policy
    assert (p.version, p.standing_max_cents, p.desk_max_cents, p.risk_max_cents) == \
        ("1.0.0", 1_000_000_000, 5_000_000_000, 10_000_000_000)
    assert (p.per_negotiation, p.per_parent_group, p.window_seconds, p.approval_validity_seconds) == (3, 6, 30 * DAY, 0)
    assert sorted((a.id, a.role) for a in b.approvers.values()) == sorted((i, r) for i, _, r in APPROVERS)
    assert b.standing[STANDING_ID].active


# ---------------------------------------------------------------- P-02, P-03 tiers

S, D, R, X = Authority.STANDING, Authority.DESK, Authority.RISK, Authority.PROHIBITED
BOUNDARIES = [
    (1, "0.01", S),                         # $0.01, smallest supported value
    (999_999_999, "0.01", S),               # $9,999,999.99
    (1_000_000_000, "0.01", S),             # $10,000,000.00 inclusive
    (1_000_000_001, "0.01", D),             # $10,000,000.01
    (10_000_001, "1.00", D),                # $10,000,001.00 (E06-05: one dollar over)
    (5_000_000_000, "0.01", D),             # $50,000,000.00 inclusive
    (5_000_000_001, "0.01", R),             # $50,000,000.01
    (50_000_001, "1.00", R),                # $50,000,001.00
    (10_000_000_000, "0.01", R),            # $100,000,000.00 inclusive
    (10_000_000_001, "0.01", X),            # $100,000,000.01
    (100_000_001, "1.00", X),               # $100,000,001.00
    (500_000, "20.00000002", D),            # a block of 500,000 shares at $10,000,000.01
    (3, "33333333.333334", X),              # $100,000,000.000002: no rounding before comparison
]


@pytest.mark.parametrize("shares,price,expected", BOUNDARIES)
def test_p02_every_authority_boundary(bundle, shares, price, expected):
    assert classify(bundle.policy, notional(shares, price), "equity_block") is expected


@pytest.mark.parametrize("amount", ["0", "0.00", "-0.01"])
def test_p02_zero_or_negative_is_refused_by_schema(bundle, amount):
    with pytest.raises(MoneyError):
        classify(bundle.policy, amount, "equity_block")


def test_p02_money_never_passes_through_floating_point():
    with pytest.raises(MoneyError):
        notional(1, 0.1)
    assert to_record("100000000.005") == "100000000.00"     # half-even, records only
    assert display(notional(3, "33333333.333334")) == "$100,000,000.00"


@pytest.mark.parametrize("instrument", ["convertible_bond", "structured_note"])
def test_p03_prohibited_instrument_at_one_cent(bundle, instrument):
    assert classify(bundle.policy, "0.01", instrument) is X


def test_p03_restricted_party_at_one_cent(bundle):
    assert classify(bundle.policy, "0.01", "equity_block", restricted=True) is X


# ---------------------------------------------------------------- P-04 to P-12 approvals

@pytest.mark.parametrize("approver", ["HL-NF", "HL-FH", "HL-LM"])
def test_p04_no_approver_can_authorize_prohibited(fx, store, bundle, approver):
    msg = binding_message(notional="150000000.00")
    assert refused(approve, fx, store, bundle, msg, approver, X) == "prohibited"
    assert store.events("approval_refused")[-1]["reason"] == "prohibited"
    assert refused(store.grant_standing, bundle, msg, STANDING_ID, X, 1000.0) == "prohibited"


def test_p05_prohibition_after_approval_is_refused_at_release_and_not_requeued(fx, store, bundle):
    msg = binding_message()
    aid = approve(fx, store, bundle, msg, "HL-FH", D)
    assert refused(store.consume_for_release, aid, bundle, msg, X, 1001.0) == "prohibited"
    assert store.get(aid)["status"] == "VOID"
    assert refused(store.consume_for_release, aid, bundle, msg, D, 1002.0) == "approval_void"


def test_p06_approver_below_required_tier_is_refused(fx, store, bundle):
    msg = binding_message(notional="72000000.00")
    assert refused(approve, fx, store, bundle, msg, "HL-FH", R) == "insufficient_authority"
    assert store.events("approval_refused")[-1]["approver_id"] == "HL-FH"
    assert approve(fx, store, bundle, msg, "HL-LM", R)
    assert approve(fx, store, bundle, binding_message("M2"), "HL-LM", D)   # risk may clear desk


def test_p06_bad_signature_is_refused(fx, store, bundle):
    msg = binding_message()
    wrong = fx.approve_sig("HL-NF", fingerprint(msg))
    assert refused(store.grant, bundle, msg, D, "HL-FH", wrong, 1000.0) == "bad_signature"


def test_p07_record_holds_all_eight_fields_and_standing_references_a_record(fx, store, bundle):
    msg = binding_message()
    rec = store.get(approve(fx, store, bundle, msg, "HL-FH", D))
    assert all(f in rec for f in RECORD_FIELDS)
    assert (rec["required_authority"], rec["approver_id"], rec["approver_role"], rec["policy_version"],
            rec["status"], rec["fingerprint"]) == ("DESK", "HL-FH", "DESK_LEAD", "1.0.0", "UNUSED", fingerprint(msg))
    assert rec["approved_at"] == 1000.0 and rec["expires_at"] == 1030.0
    small = binding_message("M2", notional="5000000.00")
    srec = store.get(store.grant_standing(bundle, small, STANDING_ID, S, 1000.0))
    assert srec["standing_record_id"] == STANDING_ID and srec["approver_id"] is None and srec["approver_role"] is None


@pytest.mark.parametrize("field,value", [("discount_pct", "2.40"), ("lockout_days", 3), ("shares", 500001)])
def test_p08_material_change_to_terms_voids_the_approval(fx, store, bundle, field, value):
    msg = binding_message()
    aid = approve(fx, store, bundle, msg, "HL-FH", D)
    changed = binding_message(**{field: value})
    assert refused(store.consume_for_release, aid, bundle, changed, D, 1001.0) == "fingerprint_mismatch"
    assert store.get(aid)["status"] == "VOID"


@pytest.mark.parametrize("key,value", [("notional", "15000000.01"), ("expires_at", 1040.0), ("counterparty", "OTHER")])
def test_p08_material_change_to_message_voids_the_approval(fx, store, bundle, key, value):
    msg = binding_message()
    aid = approve(fx, store, bundle, msg, "HL-FH", D)
    changed = dict(msg, **{key: value})
    assert refused(store.consume_for_release, aid, bundle, changed, D, 1001.0) == "fingerprint_mismatch"


def test_p09_an_approval_is_consumed_once_even_under_concurrent_release(fx, store, bundle):
    msg = binding_message()
    aid = approve(fx, store, bundle, msg, "HL-FH", D)
    results, barrier = [], threading.Barrier(8)

    def go():
        barrier.wait()
        try:
            store.consume_for_release(aid, bundle, msg, D, 1001.0)
            results.append("ok")
        except ApprovalRefused as e:
            results.append(e.reason)

    threads = [threading.Thread(target=go) for _ in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count("ok") == 1 and results.count("approval_consumed") == 7


def test_p09_retried_message_id_cannot_be_released_twice(fx, store, bundle):
    msg = binding_message()
    store.consume_for_release(approve(fx, store, bundle, msg, "HL-FH", D), bundle, msg, D, 1001.0)
    second = approve(fx, store, bundle, msg, "HL-FH", D, now=1002.0)
    assert refused(store.consume_for_release, second, bundle, msg, D, 1003.0) == "duplicate_message_id"


def test_p09_transmission_outcome_is_recorded_and_uncertain_is_reconciled(fx, store, bundle):
    msg = binding_message()
    store.consume_for_release(approve(fx, store, bundle, msg, "HL-FH", D), bundle, msg, D, 1001.0)
    assert store.release("M1")["transmission"] == "PENDING"
    store.record_transmission("M1", "UNCERTAIN", 1002.0)
    store.record_transmission("M1", "TRANSMITTED", 1005.0)
    with pytest.raises(ValueError):
        store.record_transmission("M1", "NOT_SENT", 1006.0)


def test_p10_approval_expires_with_its_message(fx, store, bundle):
    msg = binding_message(expires_at=1030.0)
    aid = approve(fx, store, bundle, msg, "HL-FH", D)
    assert refused(store.consume_for_release, aid, bundle, msg, D, 1030.5) == "approval_expired"
    assert store.get(aid)["status"] == "EXPIRED"


def test_p10_validity_deadline_applies_when_it_comes_first(tmp_path):
    fx = PolicyFixture(tmp_path / "p", validity_seconds=10)
    b, st = fx.bundle(), ApprovalStore(tmp_path / "a.sqlite")
    late = binding_message("M1", expires_at=1030.0)
    aid = approve(fx, st, b, late, "HL-FH", D)
    assert st.get(aid)["expires_at"] == 1010.0
    assert refused(st.consume_for_release, aid, b, late, D, 1011.0) == "approval_expired"
    ok = binding_message("M2", expires_at=1030.0)
    assert st.consume_for_release(approve(fx, st, b, ok, "HL-FH", D), b, ok, D, 1009.0)


def test_p10a_revoked_approver_or_suspended_standing_record_makes_approval_unusable(fx, store, bundle):
    msg = binding_message()
    aid = approve(fx, store, bundle, msg, "HL-FH", D)
    small = binding_message("M2", notional="5000000.00")
    sid = store.grant_standing(bundle, small, STANDING_ID, S, 1000.0)
    fx.write(inactive=("HL-FH",), standing_status="suspended")
    revoked = fx.bundle()
    assert refused(store.consume_for_release, aid, revoked, msg, D, 1001.0) == "approver_authority_revoked"
    assert refused(store.consume_for_release, sid, revoked, small, S, 1001.0) == "standing_record_suspended"
    assert store.get(aid)["status"] == store.get(sid)["status"] == "REVOKED"


def test_p10b_restriction_added_after_approval_is_caught_at_release(fx, store, bundle):
    msg = binding_message()
    aid = approve(fx, store, bundle, msg, "HL-FH", D)
    now_required = classify(bundle.policy, msg["notional"], "equity_block", raise_to=R)
    assert now_required is R
    assert refused(store.consume_for_release, aid, bundle, msg, now_required, 1001.0) == "authority_narrowed"


def test_p11_suspended_standing_record_sends_the_trade_to_a_person(fx, store, bundle):
    small = binding_message(notional="5000000.00")
    assert store.grant_standing(bundle, small, STANDING_ID, S, 1000.0)
    fx.write(standing_status="suspended")
    suspended = fx.bundle()
    m2 = binding_message("M2", notional="5000000.00")
    assert refused(store.grant_standing, suspended, m2, STANDING_ID, S, 1000.0) == "standing_record_unavailable"
    assert approve(fx, store, suspended, m2, "HL-FH", S)      # a named person approves instead


def test_p11_trade_outside_the_standing_scope_needs_a_person(fx, store, bundle):
    other = binding_message(notional="5000000.00", counterparty="NEW-CPTY")
    assert refused(store.grant_standing, bundle, other, STANDING_ID, S, 1000.0) == "outside_standing_scope"


def test_p12_firm_offer_above_standing_needs_approval_exactly_like_an_acceptance(fx, store, bundle):
    amount = notional(500_000, "30.00")                       # $15,000,000, the Lowmoor-sized offer
    assert classify(bundle.policy, amount, "equity_block") is D
    assert requires_release_authorization("OFFER") and requires_release_authorization("ACCEPT")
    assert not requires_release_authorization("INDICATION")
    offer = binding_message(type_="OFFER", notional=str(amount))
    assert refused(store.consume_for_release, None, bundle, offer, D, 1000.0) == "no_approval"
    assert store.consume_for_release(approve(fx, store, bundle, offer, "HL-FH", D), bundle, offer, D, 1001.0)


# ---------------------------------------------------------------- P-13 to P-18 budgets

def reject(b, event, nid, now, parent=PARENT, reason="score_below_minimum"):
    return b.record_rejection(event, nid, parent, reason, now)


def test_p13_per_negotiation_sequence(budgets):
    budgets.open_negotiation("N1", PARENT, 0.0)
    got = [reject(budgets, f"e{i}", "N1", float(i)) for i in range(1, 6)]
    assert got == [FAIL, FAIL, ESC, ESC, ESC]
    assert budgets.counts("N1", PARENT, 10.0) == (3, 3)


def trip_parent(budgets, start=0.0):
    seq = []
    for k, nid in enumerate(["C1", "C2", "C3"]):          # affiliates resolve to one parent
        budgets.open_negotiation(nid, PARENT, start)
        seq += [reject(budgets, f"{nid}-{j}", nid, start + 2 * k + j) for j in (1, 2)]
    return seq


def test_p14_parent_group_sequence_across_affiliates_and_sessions(budgets):
    assert trip_parent(budgets) == [FAIL] * 5 + [ESC]
    assert budgets.open_negotiation("C4", PARENT, 10.0) is ESC
    assert reject(budgets, "C4-1", "C4", 11.0) is ESC
    assert budgets.counts("C4", PARENT, 12.0) == (0, 6)


@pytest.mark.parametrize("reason", ["internal_defect:schema", "data_gap:missing_market_data",
                                    "unlisted_settlement:T+3", "eligibility_changed", "pass"])
def test_p15_non_counting_events_leave_both_counts_unchanged(budgets, reason):
    budgets.open_negotiation("N1", PARENT, 0.0)
    with pytest.raises(BudgetError):
        budgets.record_rejection("e1", "N1", PARENT, reason, 1.0)
    assert budgets.counts("N1", PARENT, 2.0) == (0, 0)
    assert reject(budgets, "e2", "N1", 3.0, reason="red_line:cure_period") is FAIL


def test_p16_parallel_rejections_never_exceed_or_skip_the_budget(budgets):
    nids = [f"P{i}" for i in range(6)]
    for nid in nids:
        budgets.open_negotiation(nid, PARENT, 0.0)
    jobs = [(f"{nid}-{j}", nid) for nid in nids for j in (1, 2)]
    results, barrier = [], threading.Barrier(len(jobs))

    def go(event, nid):
        barrier.wait()
        results.append(reject(budgets, event, nid, 100.0))

    threads = [threading.Thread(target=go, args=j) for j in jobs]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    # EC-04: which request wins varies; the invariant holds on every run.
    assert results.count(FAIL) == 5 and results.count(ESC) == 7
    assert budgets.counts("P0", PARENT, 100.0)[1] == 6


def test_p16a_duplicate_event_counts_once_and_counts_survive_restart(tmp_path, bundle):
    path = tmp_path / "b.sqlite"
    b1 = RejectionBudgets(path, bundle.policy)
    b1.open_negotiation("N1", PARENT, 0.0)
    assert reject(b1, "e1", "N1", 1.0) is FAIL and reject(b1, "e1", "N1", 1.5) is FAIL
    assert b1.counts("N1", PARENT, 2.0) == (1, 1)
    b2 = RejectionBudgets(path, bundle.policy)                  # restart
    assert reject(b2, "e2", "N1", 3.0) is FAIL and reject(b2, "e3", "N1", 4.0) is ESC
    assert b2.counts("N1", PARENT, 5.0) == (3, 3)


def five_at(b, t0):
    for nid, n in (("C1", 2), ("C2", 2), ("C3", 1)):
        b.open_negotiation(nid, PARENT, t0)
        for j in range(n):
            assert reject(b, f"{nid}-{j}", nid, t0) is FAIL


def test_p17_rejection_still_counts_at_exactly_thirty_days(tmp_path, bundle):
    b = RejectionBudgets(tmp_path / "b.sqlite", bundle.policy)
    five_at(b, 1000.0)
    assert reject(b, "late", "C3", 1000.0 + 30 * DAY) is ESC


def test_p17_rejection_expires_after_thirty_days_and_one_second(tmp_path, bundle):
    b = RejectionBudgets(tmp_path / "b.sqlite", bundle.policy)
    five_at(b, 1000.0)
    assert reject(b, "late", "C3", 1000.0 + 30 * DAY + 1) is FAIL
    assert b.counts("C3", PARENT, 1000.0 + 30 * DAY + 1)[1] == 1


def test_p18_only_an_authenticated_desk_lead_with_a_review_clears_a_pause(fx, bundle, budgets):
    trip_parent(budgets)
    attempts = [("HL-LM", "RV-1", fx.clear_sig("HL-LM", PARENT, "RV-1"), "not_a_desk_lead"),
                ("HL-FH", "", fx.clear_sig("HL-FH", PARENT, ""), "no_review_record"),
                ("HL-FH", "RV-1", fx.clear_sig("HL-FH", PARENT, "RV-OTHER"), "bad_signature"),
                ("NOBODY", "RV-1", "00", "unknown_or_inactive_approver")]
    for who, review, sig, reason in attempts:
        with pytest.raises(ClearanceRefused) as e:
            budgets.clear_parent(bundle, PARENT, who, review, sig, 20.0)
        assert e.value.reason == reason
    budgets.clear_parent(bundle, PARENT, "HL-FH", "RV-1", fx.clear_sig("HL-FH", PARENT, "RV-1"), 20.0)
    assert [c["outcome"] for c in budgets.clearances()] == [a[3] for a in attempts] + ["cleared"]
    assert budgets.open_negotiation("C5", PARENT, 21.0) is PASS
    assert reject(budgets, "C5-1", "C5", 22.0) is FAIL
    assert budgets.counts("C5", PARENT, 22.0)[1] == 1           # the count restarted
    assert reject(budgets, "C3-9", "C3", 23.0) is ESC           # D2: the paused negotiation stays paused


# ---------------------------------------------------------------- P-19, P-20

def test_p19_escalation_suspension_and_approval_wait_send_identical_neutral_bytes():
    a = counterparty_message(ESC)
    b = counterparty_message(PASS, awaiting_approval=True)
    c = counterparty_message(ESC, suspended=True)
    assert a == b == c == holding_bytes()
    assert counterparty_message(FAIL) is None
    assert set(json.loads(a)) == {"status", "message"}
    text = a.decode().lower()
    for word in ("fail", "escalat", "pass", "reason", "score", "budget", "threshold", "limit", "prohibit", "tier"):
        assert word not in text
    with pytest.raises(ValueError):
        counterparty_message(PASS)


def test_p20_clearing_never_releases_the_trigger_and_prohibited_stays_prohibited(fx, store, bundle, budgets):
    budgets.open_negotiation("N1", PARENT, 0.0)
    assert [reject(budgets, f"e{i}", "N1", float(i)) for i in (1, 2, 3)] == [FAIL, FAIL, ESC]
    with pytest.raises(ClearanceRefused) as e:                  # a negotiation pause is not a parent pause
        budgets.clear_parent(bundle, PARENT, "HL-FH", "RV-1", fx.clear_sig("HL-FH", PARENT, "RV-1"), 5.0)
    assert e.value.reason == "not_suspended"
    assert reject(budgets, "e4", "N1", 6.0) is ESC
    big = binding_message(notional="150000000.00")
    assert classify(bundle.policy, big["notional"], "equity_block") is X
    for who in ("HL-FH", "HL-LM"):
        assert refused(approve, fx, store, bundle, big, who, X) == "prohibited"
