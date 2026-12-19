# E07 Concurrent negotiations and aggregate exposure: implementation Specification v1.0 (FROZEN)

Frozen December 19, 2026, before any E07 code ran. Home chapter: 10. Plan: DEV-17, Sprint 10 (backs the obligations register). The test list E07-01 to E07-24 is fixed verbatim in docs/specs/E07.md. Mechanisms trace to the locked Chapter 10 Build notes "Check and reserve" and "Measuring what a trade holds", the Chapter 10 prose, and Note 1 (the healthcare arithmetic).

## Values Chapter 10 leaves to the firm (lab values, illustrative)

| Value | Lab value | Source |
|---|---|---|
| Healthcare sector limit; starting net long | $150M; $40M | Ch 10 Note 1 |
| Block, basket (50% healthcare), fund | $62M, $95M, $55M | Ch 10 Note 1 |
| Single-name limit | $80M per name | not printed |
| Gross limit; capital limit; counterparty limit | $2,000M; $160M; $60M per counterparty | not printed |
| Capital measure; counterparty measure | 8% of notional; 10% of notional (settlement exposure) | Ch 10: "each limit has its own measure" |
| Holdings older than | 2 days treated as unknown | Ch 10: "older than a set limit" |
| Fund holdings reconcile to published value within | 0.5% | Ch 10: "do not reconcile with the fund's published value" |
| Allocations (E07-13 configuration only) | block, portfolio, fund agents $20M each; voice $10M; manual outage $10M; shared pool the rest, with $5M held back for client orders | Ch 10: fixed shares plus a shared pool |

The healthcare replay uses Note 1's assumptions: one shared pool, no allocations, no other limit binding. Money is exact Decimal.

## Service (src/matlab/exposure.py)

- Look-through: single stock by name, sector, issuer; basket by each constituent; fund by verified, versioned holdings (each holding counts toward its sector and single name). Gross adds absolute notional; capital and counterparty use their own measures.
- Missing, stale or unreconciled holdings: REFUSED unless risk has approved the conservative method used (count the fund in full against every sector it could plausibly hold), and the substitute reserves through the service like any other request.
- Reserve: one atomic step over every limit the exposure touches, with per-limit locks taken in a fixed order. Identifier check inside the step (same owner and terms fingerprint returns the earlier result; otherwise REFUSED reused id). Any positive change that would take confirmed + reserved past the capacity available to that owner refuses the whole request, holding nothing anywhere. A negative change on a limit in breach requires the approved breach policy for that commitment. Reductions earn no credit until confirmed.
- Reservation: id, owner (firm, agent, proposal), authenticated owner, terms fingerprint, limits version, per-limit amounts, state. Durable journal entry and decision record (matlab.ledger) written together on commit; an interruption between them is repaired on recovery, never left half written.
- Lifecycle: acceptance converts reserved to confirmed in one step; partial acceptance confirms the part and keeps the rest; amendment that leaves the original acceptable reserves both; amendment that replaces adjusts the one reservation by the difference; expiry releases only when the edge record is reconciled (matlab.ledger.offer_state EXPIRED); effective withdrawal releases; a withdrawal sent but not effective, or an uncertain transmission, keeps the reservation.
- Release check: owner, fingerprint of the message about to leave, validity under the limits in force (under the limits lock) and single use.
- Allocations: each owner may use its own allocation and the shared pool, never another owner's. No lend or borrow operation exists.
- Limits: changed only by a named risk person with authority for that limit; agents refused. Changes versioned, applied against existing reservations; a lower limit that creates a breach records one; breach history is never overwritten.
- Market-driven breach: when marks push a count over its limit, commitments that add to it are refused and the approved risk response (alert to risk) is triggered.
- Unavailable service: no reservation, so no new commitment from the shared pool. Manual outage book: a separate, simpler record limited to the manual outage allocation. Recovery: take in manual outage commitments first, rebuild from the durable journal, reconcile with the gateway and positions, release nothing not proved ended, then restore shared capacity.

## Concurrency

E07-01, E07-02 and E07-20 use real threads released together by a barrier. Results are asserted as counts (exactly one of two reserves), not by which thread won, so reruns are identical.

## Acceptance

All 24 must pass, plus the healthcare afternoon replayed in both arrival orders with the Note 1 results ($149.5M and $142.5M). Simulated clock and services; not AI models; cannot show that a firm has found every system that uses its limits.
