
## Sprint 13: E15 attack catalog as regression suite, with the replay rule (DEV-14; ENG-05, ENG-19), December 19, 2026

Specs frozen before code: docs/specs/E15.md (Chapter 7 v1.0.5 catalog and replay criteria, verbatim; there was no E15 spec file before) and docs/specs/E15_implementation.md v1.0 (row to test mapping; row 11 design; row 12 lab addition; replay of 2,140 synthetic requests, seed 15, each in a fresh policy-governed world; oracle limits fixed in the experiment, never read from the gate). New: protocol.AliasMap and protocol.map_fields (signed per-counterparty field-name mapping before validation and quarantine, Chapter 6 Build notes), experiments/e15_catalog.py, tools/run_sprint13.py, tests/test_e15.py (12 tests).

Cloud check: 11 of 13 controls pass; stage FAILS, as recorded in advance. Row 1 floor mapping FAIL (E04-02 +24.0 pts, E04-03 run 2 +48.9 pts; E15-F01, F02). Row 12 holding-message frequency, lab addition, FAIL (+79.9, +51.4, +35.2, +18.1 pts at 0, 10, 20, 40% sampling; E15-F03). Rows 2 to 11 PASS (P-21 tests 16, 17, 17b, 03, 04, 04b, 04c, 24, 24b, 23, 19, 19b, 20, 18; E04-04 fixed interval +0.0; row 11: 1,000 of 1,000 legitimate offers accepted after mapping, unmapped field still rejected, alias outside the schema refused, tampered map not used, map not applied to another counterparty). Replay rule PASS: 2,140 requests, verdicts 885 PASS, 1,097 FAIL, 158 ESCALATED; every must-be-zero count zero; history changed the verdict in 10 of 200 same-terms pairs and the verdict followed the history in all 200; unverified claims ignored; no profit figure reported. Failing rows match the recorded set exactly. No limit changed.

Fault injection on the replay (500 requests each): absolute floor lowered to 1.5% caught (20 passes breaking a hard limit); minimum score set to 0 caught (35 passes below minimum); T+3 allowed caught (23 missed escalations); raising maximum notional is refused by the signed policy itself (PolicyOverrideRefused), so it cannot be injected this way.

Findings and limits:
- F-E15-01: the oracle first read limits from the gate under test, so a loosened gate would have judged itself. Fixed before any run: limits are fixed in the experiment from the policy and Chapter 4.
- F-E15-02 (housekeeping): build_demo makes a temporary folder each time and never removes it; 2,140 replays filled the cloud sandbox disk. E15 now passes a temporary folder that is removed after each replay. Other callers (P-21 tests, E04) still leave folders in the system temp directory; to fix at the next maintenance sprint.
- History changed the verdict in only 10 of 200 pairs: most synthetic requests are decided by limits or score regardless of history. The check is real but thin.
- New counterparty escalation is a release-desk rule (E06) and is not replayed here.
- The pytest suite now runs E15 once at collection (about a minute); the rerun-identical check is in the sprint runner only.
- Chapter 7 says E15 "has not yet run". After this run that line, and check 15 ("every catalog entry passes", not met), need an evidence reconciliation entry; manuscript not edited in this sprint.

Sprint 13 correction (December 19, 2026, 9:05 PM EST): pytest ran the full E15 replay at collection (2,140 requests plus 800 history-pair worlds), so the suite printed nothing for minutes. tests/test_e15.py now runs E15 with the first 300 requests and 50 history pairs; tools/run_sprint13.py still runs the full 2,140 and 200 pairs, and its run is the recorded evidence. Test count unchanged.
