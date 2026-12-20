# Audit correction: five code defects found by the Phase 2 audit (Specification v1.0, FROZEN)

Frozen December 20, 2026, before any fix. Source: docs/audit_phase2_results_v1.0.md (HEAD 7985f9b). Authorized by the author's decision to audit all six modules with findings handled as for E12. Each check below must fail against the committed code and pass after the fix. The recorded runs of E07, E13, E14 and E10 stand as the record of what the committed code did.

| Check | Defect | Pass if |
|---|---|---|
| A1 (F-AUD-01, E07) | Fund holdings are "reconciled" only by checking that weights sum to one; the published value is never compared | Holdings carry market values, and holdings whose values do not reconcile with the fund's published value within 0.5% are refused (unusable), even when their weights sum to one; holdings without values are refused |
| A2 (F-AUD-02, E13) | Daily checkpoint signatures are verified as of time zero, so a key revoked before signing still verifies | The checkpoint records when it was signed, inside what is signed; reconciliation verifies each signature at that time; a checkpoint signed after its key was revoked fails; one signed before still verifies |
| A3 (F-AUD-03, E14) | The information rule for people trusts an item's label | An item is accepted only if it has exactly the approved summary's structure (source, age, lenders aggregated, empty names, customer-supplied count and median, competitor-sent count with used false); any extra content, such as named competitor quotes, is refused |
| A4 (F-AUD-04, E10; material) | The release step's matching check binds shares, discount and notional but not the instrument, side or counterparty | Inside the release step the message's instrument, looked up in the institution's security register, must equal the matched listing (ISIN and venue); the institution must be the matched buyer when it buys and seller when it sells; the message's counterparty must be the matched other party. An offer naming a different security, or a different counterparty, is not released |
| A5 (F-AUD-05, E10) | The obligations list reads a key that received messages never carry, so arrived-but-unbooked acceptances are never listed | An acceptance that reached the gateway for an open offer, and was not booked, appears in arrived_unbooked |

Experiment changes required, recorded: E07's fund fixture gains a market value per holding (weight times the published value); E10's world registers XYZ in each institution's security register as the listing both firms match (the ADR on XNYS).

Limits, recorded: A2 trusts the signer's stated signing time; a signer who backdates cannot be caught without an outside time-stamp (as in Chapter 8). A3 checks structure; the summary is not cryptographically authenticated, because in the lab it is produced in the same program.

Acceptance: A1 to A5 fail against 7985f9b and pass after the fix; the full suite passes; compare_head shows which recorded results changed; new citable runs for every changed experiment, reproduced in the clean account; then manuscript corrections (PC-06).

## Amendment 1 (December 20, 2026, after the first post-fix run, before any citable run)

The A2 fix adds the signing time ("at") to the checkpoint, inside what is signed. E13-15 asserted that a checkpoint carries exactly day, count, root, firm and signature, following E13_implementation.md ("count, root fingerprint and signature only"). The first post-fix run therefore failed E13-15. The signing time is not private content and discloses nothing E13-15 protects; E13-15's field set is extended by "at" and nothing else, and its other assertions are unchanged. Recorded as a deviation from E13_implementation.md. The alternative, verifying checkpoints at reconciliation time with no new field, would make every checkpoint signed before a later revocation unverifiable, and was not chosen. The author may reverse this choice.
