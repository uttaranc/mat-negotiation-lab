# Traceability matrix, mat-negotiation-lab v1.0.0-rc1

Release candidate v1.0.0-rc1, prepared December 20, 2026, against HEAD 5df4b26 (audit correction closed). Private repository. Not for distribution until employer IP and external-release review (G01) is complete.

## Chapter to evidence

| Ch | Experiment | Specification (docs/specs/) | Tests | Runner | Recorded run | Manuscript note |
|---|---|---|---|---|---|---|
| 1 | E01 | E01.md | tests/test_e01.py | tools/run_e01.py | `e01_2026-12-19_3d14ebc9` | Ch1 Note 4 |
| 4 | E02 | E02.md | tests/test_e02_e03.py | tools/run_sprint4.py | `e02_2026-12-19_f85716a1` | Ch4 Notes 3 to 5 and Note 11 |
| 4 | E03 | E03_grid.md | tests/test_e02_e03.py | tools/run_sprint4.py | `e03g_2026-12-19_21682a2f` | Ch4 Notes 3 to 5 and Note 11 |
| 5 | E04 | E04_extension.md | tests/test_e04x_e05p.py | tools/run_sprint5.py | `e04x_2026-12-19_bab29f06` | Ch5 Notes 5 and 7 |
| 5 | E04-03 | E04_03_amendment_A1.md | tests/test_e04_03_run2.py | tools/run_e04_03_run2.py | `e04-03r2_2026-12-19_97898ae1` | Ch5 Notes 5 and 7 |
| 4 | E05 | Ch4 Build notes (no separate spec file) | tests/test_e04x_e05p.py | tools/run_sprint5.py | `e05p_2026-12-19_347456d7` | Ch4 Notes 3 to 5 and Note 11 |
| 2 | E06 | E06.md, E06_implementation.md | tests/test_e06.py | tools/run_sprint7.py | `e06_2026-12-19_0f6c13a4` | Ch2 Note 7 |
| 3 | E11 | E11.md, E11_implementation.md | tests/test_e11.py | tools/run_sprint8.py | `e11_2026-12-19_85b6d9d6` | Ch3 Note 4 |
| 3 | E11 IC-04 | E11_supplement_IC04.md + addenda 1 to 4 | tests/test_e11_supplement_ic04.py | tools/run_ic04.py | `e11s-ic04_2026-12-19_a28d0380` | Ch3 Note 4 |
| 8 | E12C | E12.md, E12_implementation.md, E12_correction.md | tests/test_e12_correction.py | tools/run_e12c.py | `e12c_2026-12-20_6b0a2e4b` | Ch8 Note 4 |
| 9 | E09 | E09.md, E09_implementation.md | tests/test_e09.py | tools/run_sprint11.py | `e09_2026-12-19_d5c676cb` | Ch9 Note 4 |
| 10 | E07 | E07.md, E07_implementation.md | tests/test_e07.py | tools/run_sprint10.py | `e07_2026-12-19_1cc043b6` | Ch10 Note 5 |
| 6 | E16 | E16.md, E16_implementation.md | tests/test_e16.py | tools/run_sprint12.py | `e16_2026-12-19_6c6d548a` | Ch6 Note 5 |
| 7 | E15 | E15.md, E15_implementation.md | tests/test_e15.py | tools/run_sprint13.py | `e15_2026-12-19_7e517253` | Ch7 Notes 6 and 7 |
| 11 | E13 | E13.md, E13_implementation.md | tests/test_e13.py | tools/run_sprint14.py | `e13_2026-12-19_c9ee3329` | Ch11 Note 5 |
| 11 | E14 | E14.md, E14_implementation.md | tests/test_e14.py | tools/run_sprint15.py | `e14_2026-12-19_0be245b6` | Ch11 Note 5 |
| 12 | E10 | E10.md, E10_implementation.md | tests/test_e10.py | tools/run_sprint16.py | `e10_2026-12-19_f94db62f` | Ch12 Note 3 |
| 10-12 | AUDITC | AUDIT_phase2_planted_defects.md, AUDIT_correction.md | tests/test_audit_correction, test_audit_tests.py | tools/run_auditc.py | `auditc_2026-12-20_4cc6af9f` | Ch11 Note 5, Ch12 Note 3 |

## Engineering requirements

| ID | Ch | Requirement | Exercised by | Status |
|---|---|---|---|---|
| ENG-01 | 2, 5 | Single transmission path for binding messages | E06; test_one_transmission_path | CLOSED (Phase 2 reproduction) |
| ENG-02 | 5 | Reply headroom measured on real hardware | E04-04 | OPEN |
| ENG-03 | 5 | Leakage against a credible public-information baseline | E04-02, E04-03, E15 | OPEN (E15-F01 to F03) |
| ENG-04 | 5 | Value per attempted negotiation | E04-08 | OPEN |
| ENG-05 | 7 | Reply time as the counterparty sees it | E15 timing row | CLOSED (December 20, 2026) |
| ENG-06 | 3 | List propagation and fail-closed copies | E11-06, 11, 13 | CLOSED (Phase 2 reproduction) |
| ENG-07 | 3 | Eligibility checked inside the release lock | E11-13, E06-13, E06-21; IC-04 | CLOSED (Phase 2 reproduction) |
| ENG-08 | 6 | Normalized matching record | E16-09, 11, 12, 15; AUDITC A4 | CLOSED (December 20, 2026) |
| ENG-09 | 6 | Matching record bound to the commitment, consumed once | E16-15; AUDITC A4 | CLOSED (December 20, 2026) |
| ENG-10 | 8 | Edge time stamps, actual approver recorded | E12-01 to 19 | CLOSED (on corrected run E12C) |
| ENG-11 | 8 | No replacement offer while an earlier one is unresolved | E12-15 | CLOSED (on corrected run E12C) |
| ENG-12 | 9 | Stop disables commitments, keeps listening and counting | E09 | CLOSED |
| ENG-13 | 9 | Freshness by source time; automatic stops | E09-09, 10, 19, 20 | CLOSED |
| ENG-14 | 10 | Shared exposure service, atomic reserve | E07 | CLOSED |
| ENG-15 | 11 | Second firm, shared rulebook | E13 | CLOSED |
| ENG-16 | 11 | Pricing inputs and band controls | E14 (corrected by F-AUD-03) | CLOSED |
| ENG-17 | 12 | Integration harness, all controls wired to the release desk | E10; AUDITC | CLOSED (December 20, 2026) |
| ENG-18 | 1 | Uncontrolled baseline | E01 | CLOSED (December 20, 2026) |
| ENG-19 | 4, 7, 8 | Policy tiers, rejection budgets, replay acceptance | E05p, E06, E10, E12, E15 replay rule | CLOSED (December 20, 2026) |

ENG-05, 08, 09, 17, 18 and 19 were closed by author decision on December 20, 2026, on the evidence listed (tracker: requirement closure record). Sixteen of nineteen requirements are closed. ENG-02, 03 and 04 stay open.
