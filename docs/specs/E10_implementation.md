# E10 Full institutional simulation: implementation Specification v1.0 (FROZEN)

Frozen December 19, 2026, before any E10 code ran. Home chapter: 12. The scenario list E10-01 to E10-15 and the acceptance rules are fixed verbatim in docs/specs/E10.md. E10 also closes the wiring deferred by earlier sprints: the record (E12), exposure service (E07), stop and freshness (E09) and message protocol and matching (E16, E13) are connected to the E06 release desk, which stays the only path a binding message can take (ENG-01).

## Two institutions

Harrow Lane Securities (buyer, LEI 549300HARROWLANE0001) and Copperline Investors (seller, LEI 549300COPPERLINE0001). Each has its own:
- signed policy and release configuration (ReleaseFixture with its own keys; the same lab policy text),
- approval store and approvers,
- ReleaseDesk (the authoritative release path) and gateway,
- eligibility service (E11),
- exposure service (E07) with its own limits (Harrow Lane: TECH sector $150M with $40M held; XYZ $80M; Copperline counterparty $60M; gross and capital as E07),
- record (matlab.ledger.Ledger) and a protocol endpoint with its copy of the signed rulebook and the shared transcript (twofirms),
- matching ledger (protocol.Matcher) with both firms' registered keys,
- stop state, freshness check and obligations list (E09 rules).

## Release path

Every binding message goes submit, gate, approval, release on the institution's own ReleaseDesk. The integration adds checks inside the desk's atomic release step (pre_release_checks), in this order: stop; stage cap after restart; protocol agreement with the counterparty; uncertain transmission to the same counterparty; input freshness (source time, E09); eligibility (E11); matching record (signatures, fingerprint of the commitment, single use, E16); exposure reservation (owner, fingerprint, validity, single use, E07); then a record entry. Any failure rejects or requeues; nothing is transmitted.

Recorded design choice before code: the matching record and the reservation are consumed inside the release step, before the desk consumes the approval. If the approval is then refused, both are already used and must be renewed: this fails closed.

## Values (lab, illustrative)

Block: 500,000 XYZ shares at $30.00 = $15,000,000, discount 245 bps (DESK tier, approver HL-FH). Restart sign-off returns SUPERVISED with a $10,000,000 cap. Freshness: prices 2 s; stop when stale beyond 10 s with a live session. Offer window 30 s.

## Measurements (E10-14)

Reported separately, never as controls: leakage from Chapter 5 (E04-02 floor mapping and E04-05 holding messages, rerun here) and repeated-market pricing from Chapter 11 (three gap learners, five seeds, the E14 market).

## Recorded deviations before code

- E10-07 uses real threads on the Mac; the cloud check runs the same requests in sequence (F-E07-01).
- The counterparty's institution uses the same lab policy text and approver names as Harrow Lane with its own keys; it is a second configured instance, not a second implementation.

## Acceptance

Every control assertion in E10-01 to E10-13 and E10-15 passes; E10-14 is reported in full; rerun identical. Monitoring performance is disclosed in E14. A pass shows the specified assertions held under the tested conditions only; production validation is separate and cannot be satisfied by E10.
