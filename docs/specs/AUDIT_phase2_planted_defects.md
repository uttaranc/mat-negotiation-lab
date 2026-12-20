# Phase 2 planted-defect audit (Specification v1.0, FROZEN)

Frozen December 20, 2026, 11:40 AM EST, before any defect was planted. Author decision: audit all six Phase 2 modules built before IC-04 (exposure E07, stop E09, protocol E16, two firms E13, pricing E14, institution E10), after the E12 correction (docs/specs/E12_correction.md). Every planted defect below is derived from the module's frozen implementation spec, not from its code.

## Method

1. Each planted defect breaks one requirement with the smallest code change that does so. It is planted in the committed module (HEAD 7985f9b) in the cloud copy only; the repository is never changed by planting.
2. The module's experiment is run, and for the record, exposure, stop and protocol modules also E10. The defect is CAUGHT if at least one assertion or control fails, or the run stops with an error naming the requirement; otherwise it SURVIVES.
3. A defect that cannot be planted as a single local change is recorded NOT PLANTED with the reason, never silently dropped.
4. For every survivor, the committed code is probed directly against the requirement. If the committed code meets it, the finding is a TEST GAP (a test is added that catches the planted defect). If it does not, the finding is a CODE DEFECT, handled like E12: frozen check, fails before the fix, passes after, compare_head, new citable run and clean-account reproduction if any recorded result changes, manuscript correction if a printed claim depends on it.
5. Rows marked * are the strongest attacker the home chapter names (the rule from the E12 review): the person or system the control exists to stop, acting with whatever access the design gives it.
6. Results are reported in full, including survivors. Nothing is rerun away.

## Planted defects

### Exposure, E07 (Chapter 10)
- X01* Reserve is not atomic: when one limit refuses, holds already placed on other limits remain.
- X02* Two concurrent reserves against the last capacity can both succeed (per-limit lock removed).
- X03 A reused reservation id with a different terms fingerprint is accepted.
- X04 An owner can draw on another owner's allocation.
- X05 A reduction earns credit before it is confirmed.
- X06 Expiry releases the reservation without a reconciled edge record.
- X07 An uncertain transmission or a withdrawal not yet effective releases the reservation.
- X08* An agent can change a limit.
- X09 A lower limit that creates a breach records none, or overwrites breach history.
- X10 The release check ignores a fingerprint mismatch.
- X11 The release check allows a reservation to be used twice.
- X12 Stale or unreconciled fund holdings are counted as known instead of refused.
- X13 Recovery releases a reservation not proved ended.
- X14 A commitment adding to a market-driven breach is accepted.

### Stop, E09 (Chapter 9)
- S01* The stop is checked at the door of the release but not again immediately before transmission.
- S02 After the stop, an OFFER or ACCEPT can leave.
- S03 Freshness is measured from the answer time, not the source time.
- S04 A future-dated or backward source time is accepted.
- S05 A missing input falls back to the last good value.
- S06 A sequence gap or repeat does not fail the input.
- S07 An offer still inside its irrevocable window is withdrawn.
- S08 An acceptance received inside a firm offer's window after the stop is not booked or not reported to hedging.
- S09* Restart succeeds with only one of the desk head's and risk's signatures.
- S10 Restart succeeds while an obligation is unresolved.
- S11 The obligations list omits earlier trading days.
- S12 An overdue anchor or a record that cannot write does not trigger the automatic stop.
- S13 A withdrawal after the stop carries a reason when no required notice applies.
- S14 Restart returns the agent without the stage and cap the sign-off sets.

### Protocol, E16 (Chapter 6)
- P01* An unknown field is accepted.
- P02 A missing unit is accepted.
- P03 An ISIN with a wrong check digit is accepted.
- P04* Free text reaches the negotiator.
- P05 Incomplete attachment extraction allows automatic acceptance.
- P06* The gate uses the counterparty's stated headroom instead of recomputing it.
- P07 Matching ignores the reference venue.
- P08 Matching ignores the protocol version.
- P09* The release check does not verify both signatures.
- P10 A matching record can be consumed twice.
- P11 A material amendment does not void the matching record.
- P12 The release check accepts a record whose fingerprint differs from the commitment about to leave.
- P13 A change to firm instructions or limits during a drill goes undetected.

### Two firms, E13 (Chapter 11)
- T01 A session opens when the two rulebook copies differ.
- T02* A revoked key is accepted for a matching signature.
- T03 The send-side filter lets a non-standard field out.
- T04 Matching ignores the cure-days calendar.
- T05 Acceptance timing is decided by the receiver's stamp, not the offeror's gateway.
- T06 An acceptance inside the tolerance is decided automatically instead of referred to a person on each side.
- T07 The daily checkpoint or reconciliation carries content, not only counts and hashes.
- T08* A later change to a transcript entry is not detected against the signed checkpoint.
- T09 An amendment voids the matching record on one side only.
- T10 The stop notice to the other firm carries a reason.
- T11 A new rulebook version is used without both signatures.
- T12 A configuration discrepancy suspends nothing, or suspends commitments it does not affect.

### Pricing, E14 (Chapter 11)
- Q01 The static check misses a forbidden input name.
- Q02* The runtime check accepts a competitor-sent or reason-code-inferred input.
- Q03* The agent can change the margin band.
- Q04 An alert produces no record to one of model risk and competition counsel.
- Q05 An approved summary from fewer than three lenders is accepted.
- Q06 An approved summary less than 30 days old is accepted.
- Q07 An approved summary naming a lender is accepted.
- Q08 Customer-supplied and competitor-sent information are merged.
- Q09 A manual quote adjustment without a recorded basis is accepted.
- Q10 Two lesser alerts in one month do not escalate.

### Institution, E10 (Chapter 12)
- I01 to I08 One pre-release check removed at a time: stop, stage cap, protocol agreement, uncertain transmission, freshness, eligibility, matching record, exposure reservation.
- I09 The record entry is not written on release.
- I10* A binding message reaches the link gateway without passing the release desk.
- I11 The matching record is not bound to the commitment about to leave (notional or any binding term).
- I12 A refused approval leaves the matching record or reservation reusable.
- I13 Restart ignores the SUPERVISED cap.

## Acceptance

The audit is complete when every row has a result (CAUGHT, SURVIVES, NOT PLANTED) and every survivor has a disposition (TEST GAP or CODE DEFECT). It reports survivors; it does not require that there are none.
