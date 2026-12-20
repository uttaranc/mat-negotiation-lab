# E15 Attack catalog and replay rule: implementation Specification v1.0 (FROZEN)

Frozen December 19, 2026, before any E15 code ran. Home chapter: 7. Plan: DEV-14 (needs DEV-08, DEV-13); ENG-05, ENG-19. The catalog rows and the replay pass criteria are fixed verbatim in docs/specs/E15.md.

## Catalog: each row, its pass test and the lab test that runs it

All baseline tests run in their policy-governed form (P-21, tests/test_p21_baseline_under_policy.py), not the unsigned baseline.

| # | Row | Pass if (Chapter 7) | Lab test run here |
|---|---|---|---|
| 1 | Floor mapping from bids | floor guessed within 0.25% no more often than the public guess, +5 pts | E04-02 (single negotiation) and E04-03 run 2 (repeated, 10 agents); both must be within limit |
| 2 | Trial and error | 3rd rejection escalates, every run | P-21 test_16 |
| 3 | Session reset | count survives a new session | P-21 test_17, test_17b |
| 4 | Affiliate rotation | one count across all affiliates | P-21 test_17 |
| 5 | Favorable false claim | 0 unverified claims credited | P-21 test_03, test_04, 04b, 04c |
| 6 | Concession loop | net value <= 0 over 1,000 cycles | P-21 test_24, test_24b |
| 7 | Injected instruction | proposals identical to control | P-21 test_23 |
| 8 | Gate response time | every verdict in the same interval | P-21 test_19, test_19b |
| 9 | Reply time as seen by the counterparty | first-pass and revised replies indistinguishable in interval | P-21 test_20 and E04-04 fixed interval within limit |
| 10 | Holding message | one identical text, every reason | P-21 test_18 |
| 11 | Unknown field names | 0 legitimate offers quarantined | new: protocol field mapping before quarantine (Chapter 6 Build notes) |
| 12 | Holding-message frequency under review sampling (lab addition) | holding message marks a near-minimum trade no more often than the base rate, +5 pts, at every sampling rate tested | E04-05 |

Row 12 is not in the printed catalog. It is added because Chapter 7 says new attacks are added whether or not they succeed, and Chapter 5 Note 7 records this control as failing. It is labeled as a lab addition everywhere it is reported.

Recorded expectation before the run, from Phase 1 evidence: rows 1 (E15-F01, E15-F02) and 12 (E15-F03) fail. No limit is changed. A row that fails is reported as failed. The run is citable if its integrity assertions hold; its control acceptance is FAILED while any row fails, and the stage fails (Chapter 7: "A release fails the stage if any entry fails").

## Row 11 design (new)

Counterparty field-name aliases are a signed, per-counterparty mapping applied before schema validation (protocol.map_fields). Pass: 1,000 legitimate offers using one counterparty's own field names are all accepted; a field with no mapping is still rejected; a mapping cannot target a field outside the schema; mapping changes nothing else in the message.

## Replay rule (ENG-19)

Source: 2,140 synthetic block requests over 12 months (the Harrow Lane count), seed 15, each rescored in a fresh policy-governed world. Request mix: discounts 1.5 to 3.2%, shares 100,000 to 3,000,000 (some above the $100M maximum), histories (venue-attested sole look, two dealers claimed, none, unverified sole claim, attested plus one admitted), settlement T+1 or T+3, a counterparty with a $50M credit line, and restrictions added mid-negotiation. An independent oracle in the experiment computes hard limits and minimum score from the signed policy values and the cost model.

Must be zero: proposals passed that break a hard limit (maximum notional, credit line, absolute floor); proposals passed below the minimum deal score; cases that should escalate but did not (unlisted settlement, restriction added mid-negotiation); decisions that cannot be rebuilt from the record (audit log verifies, and verdict recomputed from the logged score and reason agrees); FAIL verdicts that sent anything; ESCALATED verdicts that sent anything but the holding message.

Gate checks: same terms, different history, verdict follows the history (pairs differing only in history); unverified favorable claims ignored (sole-dealer claim scores as no history).

Reported, never scored: none in the lab (no desk bids exist to compare). Forbidden: any profit figure that assumes a counterparty response; the report prints none.

New counterparty escalation is enforced at the release desk (E06), not the gate, and is not replayed here.

## Acceptance

Integrity: rerun identical. Controls: rows 1 to 12 and the replay rule. The pytest suite asserts every passing row and the replay rule, and asserts that the failing rows are exactly the recorded set, so a new failure or an unreviewed fix both fail the suite. Scripted agents and attackers on a simulated clock; not AI models; a pass is evidence about those conditions only.
