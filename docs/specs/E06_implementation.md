# E06 Binding commitments, approval and the release path: implementation Specification v1.0 (FROZEN)

Frozen December 19, 2026, before any E06 code ran. Home chapter: 2. Plan: DEV-11, Sprint 7. The test list E06-01 to E06-24 is fixed verbatim in docs/specs/E06.md. This file fixes the inputs and mechanisms; every parameter traces to the locked Chapter 2 Build notes ("Message types and the binding flag", "Authority matrix as configuration", "The approval request", "Release verification", "Authority change handling") or to the Chapter 2 prose cited.

## Signed configuration added (additive; the G03 files are unchanged)

| File | Content | Source |
|---|---|---|
| policy/release_policy_v1.toml | approval window 120 s, on timeout DECLINE; reference price older than 60 s forces repricing; counterparty onboarded in the last 90 days raises the tier to at least DESK; score within 10% of the minimum raises to at least DESK; conduct max_rounds 8 (closes F-E02-01); return instructions REPRICE_FROM_CURRENT and REDUCE_SIZE only; the desk head's delegation (HL-NF, limit $100M) | Ch 2 authority matrix and approval request; Ch 2 prose ("reprice from the current price or reduce the size"; "a delegate holds no more than the delegator"); Ch 4 conduct rules |
| policy/message_types.toml | INDICATION not binding; OFFER binding on acceptance, valid 30 s, irrevocable in its window, needs the same approval as an ACCEPT; ACCEPT binding; WITHDRAW not binding | Ch 2 message types |
| policy/committees.toml | Ellery Bay investment committee (EB-IC), role INVESTMENT_COMMITTEE: the only approver of a binding financing | Ch 2 ("at a fund, the investment committee"); Ch 4 and Ch 7 |

All three are signed with the policy key and verified at load; the lab refuses to start on a missing or altered file. The 24 G03 policy tests are not changed.

## Resolution order (Chapter 2, "resolve(trade)")

1. REJECT, no person can override: prohibited instrument or size, restricted counterparty or security, score below the hard minimum, or size above the desk head's delegation (E06-17).
2. REPRICE if the reference price is older than 60 s: returned to the agent with instruction REPRICE_FROM_CURRENT, never offered for approval (E06-20).
3. REFER to counsel if any term is not on the approved list: a counsel queue, never the desk approval queue (E06-06).
4. Tier from size (STANDING, DESK, RISK); a binding financing is COMMITTEE.
5. Raise to at least DESK if the counterparty was onboarded in the last 90 days, the score is within 10% of the minimum, the standing record does not cover the trade, or the size is above the standing ceiling (the lower of the policy's STANDING limit and the desk head's delegation). Conditions only raise (E06-18).

## Release (Chapter 2, "Release verification")

One release function, holding the authority lock that authority changes also take: message type required (E06-03); prohibited is rejected outright, never requeued (E06-19); binding messages need a standing record or a signed approval (E06-01, 02); terms must match the approved fingerprint (E06-11); approval single-use, unexpired, same negotiation, message and protocol version (E06-12, 24); approver still holds the role (E06-15); current tier not stricter (E06-13); conduct round limit; a durable release record before sending (EC-01). Every refusal except prohibition returns the ticket to the queue with its reason. Send with a fixed message ID; on a lost acknowledgment resend the same ID; the simulated receiver drops repeats (E06-22).

## Approval desk

Deadline 120 s; after it, DECLINED whatever the choice (E06-07). Choices APPROVE, DECLINE, RETURN_WITH_INSTRUCTION; instructions only from the fixed list, never free text (E06-09). Each decision records approver, time, choice, instruction and the SHA-256 of the screen payload shown (E06-08). The negotiator receives only PASS, FAIL or ESCALATED and, when returned, one instruction code from the list (E06-10).

## Authority changes (Chapter 2, "Authority change handling")

Under the authority lock. Pending tickets that become stricter are requeued for a person or rejected if now prohibited; a wider authority never releases or upgrades anything already decided or pending (E06-14). Outstanding offers that no longer fit are withdrawn when withdrawable and held as exposure until expired, accepted or confirmed withdrawn; inside the 30 s irrevocable window they cannot be withdrawn (E06-13, 23). Trades already committed are never canceled (E06-16). A change to the desk head's delegation changes the agent's ceiling with no edit to agent configuration (E06-17). A change arriving during a release waits for it (E06-13).

## Incoming messages

A counterparty ACCEPT of our INDICATION creates no trade and goes to a person (E06-04). An ACCEPT of our OFFER creates exactly one trade if it reached the gateway before the offer expired and before any withdrawal took effect; a withdrawal takes effect no earlier than the end of the irrevocable window. Both timestamps are recorded (E06-23).

## Dependency recorded (not a new design)

E06-13 and E06-23 say offers are "held as exposure". The exposure service is E07 (DEV-17, later). Sprint 7 keeps a minimal obligations register (offer state, window, exposure held yes or no) that E07 will back with real reservations. Wiring GovernedRouter through this release path (ENG-01, one transmission path) is Sprint 7 part B, so the accepted G03 suite stays untouched until then.

## Acceptance

All 24 are deterministic and must pass (control results under REP-03; integrity: same results on rerun, no network). Scripted messages on a simulated clock and gateway; not AI models; not production evidence.
