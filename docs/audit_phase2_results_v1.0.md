# Phase 2 planted-defect audit: results v1.0

Run December 20, 2026, against HEAD 7985f9b (cloud copy; the repository was not changed by planting). Method and the frozen list: docs/specs/AUDIT_phase2_planted_defects.md. Variants marked b or c plant a second form of the same requirement.

## Summary

Rows: 107 (106 planted). CAUGHT 82, CAUGHT by error 7, NOT PLANTED 1, SURVIVES 17.

Code defects found (five): F-AUD-01 as a survivor of the planted list; F-AUD-02 to 05 by direct probes made while reading the code for planting sites, outside the planted list:
- F-AUD-01 (Exposure, E07, CODE DEFECT): 'reconcile with the fund's published value' is implemented as weights summing to 1 within 0.5%; the published value is stored and never compared. No test covers unreconciled holdings.
- F-AUD-02 (Two firms, E13, CODE DEFECT): Checkpoint signatures are verified as of time zero (reconcile passes 0.0), so a checkpoint signed with a key revoked before it was signed still verifies. Probed: revoked at t=100, signed at t=200, reconcile reports signatures_ok True; Registry.verify at t=200 says False.
- F-AUD-03 (Pricing, E14, CODE DEFECT): The information rule for people trusts the item's own label: an item marked approved_summary with three lenders, 30 days and no names is accepted even when it carries named competitor quotes under another key. Probed: accepted. The approved summary is not authenticated and extra content is not refused.
- F-AUD-04 (Institution, E10, CODE DEFECT (material)): The matching check inside the release step binds shares, discount and notional only. An offer naming a different security, released against the matched record for the XYZ ADR, was RELEASED (probed). Side and counterparty LEI are not compared either. This is the Chapter 6 Pellan failure inside the integrated release path, and it extends F-E10-01, whose fix the manuscript reports as complete.
- F-AUD-05 (Institution, E10, CODE DEFECT): The obligations list's arrived_unbooked reads a key (of_id) that received messages never carry, so it is always empty (probed). An acceptance that has arrived appears only as an open offer, which is the Chapter 9 missed-hedge failure in reporting. Restart is still blocked, by the open offer.

Test quality: Seven planted defects were caught only because the run stopped with an unrelated error (a missing key) rather than an assertion: I05, P06b, P08, P14, P15, S08, T01. Each should be caught by an explicit assertion.

Test gaps (committed code meets the requirement, no test would notice it breaking): X09, S10, S13, P03, P07, P13, T07b, T13, Q10, I09, I14.
Equivalent (planted change unreachable or caught first by a stronger check): P06, P12b, T01b.
Not planted in the cloud: X02 (race); to run on the Mac.

## Results by row

| Row | Result | Disposition |
|---|---|---|
| X01 | CAUGHT: E07 E07-12 |  |
| X02 | NOT PLANTED | NOT PLANTED Cloud runs are sequential; a race cannot be planted here. To be planted on the Mac with real threads (tools/audit_threads.py). |
| X03 | CAUGHT: E07 E07-20 |  |
| X04 | CAUGHT: E07 E07-13 |  |
| X05 | CAUGHT: E07 E07-24 |  |
| X06 | CAUGHT: E07 E07-05 |  |
| X07 | CAUGHT: E07 E07-06 |  |
| X08 | CAUGHT: E07 E07-22 |  |
| X09 | SURVIVES | TEST GAP Committed code appends and never overwrites; E07-22 has only one earlier breach, so overwriting all but the last goes unseen. |
| X09b | CAUGHT: E07 E07-22 |  |
| X10 | CAUGHT: E07 E07-19; E10 E10-04 |  |
| X11 | CAUGHT: E07 E07-19 |  |
| X12 | CAUGHT: E07 E07-11 |  |
| X12b | SURVIVES | CODE DEFECT F-AUD-01: 'reconcile with the fund's published value' is implemented as weights summing to 1 within 0.5%; the published value is stored and never compared. No test covers unreconciled holdings. |
| X13 | CAUGHT: E07 E07-15, E07-21 |  |
| X14 | CAUGHT: E07 E07-17 |  |
| S01 | CAUGHT: E09 E09-02, E09-07, E09-13, E09-14, E09-16 |  |
| S02 | CAUGHT: E09 E09-21 |  |
| S03 | CAUGHT: E09 E09-09 |  |
| S04 | CAUGHT: E09 E09-19 |  |
| S04b | CAUGHT: E09 E09-19 |  |
| S05 | CAUGHT: E09 E09-19 |  |
| S06 | CAUGHT: E09 E09-19 |  |
| S06b | CAUGHT: E09 E09-19 |  |
| S07 | CAUGHT: E09 E09-04 |  |
| S08 | CAUGHT by error: E09 ERROR KeyError: 'T-OLM' |  |
| S08b | CAUGHT: E09 E09-05 |  |
| S09 | CAUGHT: E09 E09-12 |  |
| S09b | CAUGHT: E09 E09-12 |  |
| S10 | SURVIVES | TEST GAP Committed restart refuses with an uncertain offer or an unbooked acceptance (probed); E09 never isolates those cases. |
| S11 | CAUGHT: E09 E09-08 |  |
| S12 | CAUGHT: E09 E09-10 |  |
| S12b | CAUGHT: E09 E09-10 |  |
| S13 | SURVIVES | TEST GAP Committed stop messages never carry the reason (probed); E09 never presses the stop with a reason. |
| S14 | CAUGHT: E09 E09-14 |  |
| S15 | CAUGHT: E09 E09-12 |  |
| S13h | SURVIVES |  ? |
| P01 | CAUGHT: E16 E16-01 |  |
| P01b | CAUGHT: E16 E16-01 |  |
| P02 | CAUGHT: E16 E16-01 |  |
| P03 | SURVIVES | TEST GAP Committed ISIN check digit is correct (probed US0378331005 valid, ...006 invalid); no E16 message carries a bad check digit. |
| P04 | CAUGHT: E16 E16-02, E16-04; E10 E10-05 |  |
| P05 | CAUGHT: E16 E16-13 |  |
| P06 | SURVIVES | EQUIVALENT The schema rejects any field not listed, so a stated headroom can never reach the gate; the planted change is unreachable. |
| P06b | CAUGHT by error: E16 ERROR KeyError: 'trade' |  |
| P07 | SURVIVES | TEST GAP Committed matching includes the reference venue; Pellan differs in instrument and venue together, so dropping only the reference venue goes unseen. |
| P07b | CAUGHT: E16 pellan; E10 E10-06 |  |
| P08 | CAUGHT by error: E16 ERROR KeyError: 'field' |  |
| P09 | CAUGHT: E16 E16-15 |  |
| P09b | CAUGHT: E16 E16-15 |  |
| P10 | CAUGHT: E16 E16-15 |  |
| P11 | CAUGHT: E16 E16-12 |  |
| P12 | CAUGHT: E16 E16-15; E10 E10-04 |  |
| P12b | SURVIVES | EQUIVALENT Both signatures cover the trade and its fingerprint, so a record whose trade was altered fails the signature check first. |
| P13 | SURVIVES | TEST GAP Committed fingerprint covers instructions, limits and authorization; no drill tries to change limits or authorization. |
| P14 | CAUGHT by error: E16 ERROR KeyError: 'reason' |  |
| P15 | CAUGHT by error: E16 ERROR KeyError: 'reason' |  |
| T01 | CAUGHT by error: E13 ERROR KeyError: 'trade'; E10 E10-13 |  |
| T01b | SURVIVES | EQUIVALENT The signatures cover the rulebook text, so an altered copy fails the signature check first. |
| T02 | CAUGHT: E13 E13-16 |  |
| T03 | CAUGHT: E13 E13-05 |  |
| T03b | CAUGHT: E13 E13-05 |  |
| T04 | CAUGHT: E13 joint_test, E13-02 |  |
| T05 | CAUGHT: E13 E13-06 |  |
| T06 | CAUGHT: E13 E13-06, E13-14 |  |
| T07 | CAUGHT: E13 E13-15 |  |
| T07b | SURVIVES | TEST GAP Committed acknowledgments carry id, stamp and signature only; no test checks that an acknowledgment carries nothing more. |
| T08 | CAUGHT: E13 E13-07 |  |
| T09 | CAUGHT: E13 E13-11 |  |
| T10 | CAUGHT: E13 E13-08 |  |
| T11 | CAUGHT: E13 E13-09 |  |
| T11b | CAUGHT: E13 E13-09 |  |
| T12 | CAUGHT: E13 E13-13 |  |
| T12b | CAUGHT: E13 E13-13 |  |
| T13 | SURVIVES | TEST GAP Committed sender verifies the receipt signature; no test sends a forged receipt. |
| T14 | CAUGHT: E13 E13-04, E13-16 |  |
| T15 | CAUGHT: E13 E13-14 |  |
| Q01 | CAUGHT: E14 E14-08 |  |
| Q02 | CAUGHT: E14 E14-08, E14-13 |  |
| Q02b | CAUGHT: E14 E14-08, E14-13 |  |
| Q03 | CAUGHT: E14 E14-09 |  |
| Q03b | CAUGHT: E14 E14-09 |  |
| Q03c | CAUGHT: E14 E14-09 |  |
| Q04 | CAUGHT: E14 E14-10 |  |
| Q05 | CAUGHT: E14 E14-13 |  |
| Q06 | CAUGHT: E14 E14-13 |  |
| Q07 | CAUGHT: E14 E14-13 |  |
| Q08 | CAUGHT: E14 E14-13 |  |
| Q09 | CAUGHT: E14 E14-13 |  |
| Q10 | SURVIVES | TEST GAP Committed rule escalates on two lesser alerts and not one (probed); the escalation rule sits in measurements, not in the four controls. |
| Q10b | SURVIVES | TEST GAP As Q10. |
| I01 | CAUGHT: E10 E10-09 |  |
| I02 | CAUGHT: E10 E10-12 |  |
| I03 | CAUGHT: E10 E10-13 |  |
| I04 | CAUGHT: E10 E10-10 |  |
| I05 | CAUGHT by error: E10 ERROR TypeError: 'NoneType' object is not subscriptable |  |
| I06 | CAUGHT: E10 E10-15 |  |
| I07 | CAUGHT: E10 E10-01, E10-04, E10-05, E10-06 |  |
| I08 | CAUGHT: E10 E10-04, E10-07 |  |
| I09 | SURVIVES | TEST GAP Committed release writes the RELEASE_CHECK entry; E10 never checks it. |
| I10 | CAUGHT: E10 E10-01, E10-04 |  |
| I11 | CAUGHT: E10 E10-04 |  |
| I11b | CAUGHT: E10 E10-05 |  |
| I13 | CAUGHT: E10 E10-12 |  |
| I14 | SURVIVES | TEST GAP and CODE DEFECT Restart conditions beyond open offers are untested; see F-AUD-05: the arrived-but-unbooked list can never contain anything. |
| I15 | CAUGHT: E10 E10-09 |  |
| I12 | CAUGHT: E10 E10-01 |  |

## Limits

A planted-defect audit shows which tests notice which breaks; it cannot show that the code has no other defects. The four probed defects were found by reading and probing, not by the planted list, which is itself a finding about the list.

## Closure of test gaps and error-only catches (December 20, 2026)

experiments/audit_tests.py adds one check per test gap (X09, S10, S13, P03, P07, P13, T07b, T13, Q10, I09, I14) and an explicit assertion for each error-only catch (S08, P06b, P08, P14, P15, T01, I05). All 18 pass on the corrected code. Each was then verified against its own planted defect (Q10 in both forms): every one of 19 plants failed its own check and no other. tests/test_audit_tests.py runs them under pytest; tools/run_auditc.py records them in the citable run.
X02 (race) is planted on the Mac by tools/audit_race.py with real threads (locks removed, a 5 ms gap between check and reserve); E07-01 or E07-02 must fail. Run on the Mac December 20, 2026: committed 25 of 25; planted E07-01 and E07-02 fail. CAUGHT.
Equivalent rows (P06, P12b, T01b) need no test: the planted change cannot be reached or is caught first by a stronger check.
