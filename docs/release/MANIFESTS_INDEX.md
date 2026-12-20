# Manifests index, mat-negotiation-lab v1.0.0-rc1

Release candidate v1.0.0-rc1, prepared December 20, 2026, against HEAD 5df4b26 (audit correction closed). Private repository. Not for distribution until employer IP and external-release review (G01) is complete.

Every run writes evidence/<run>/manifest.json (code commit, input file hashes, signed policy fingerprints, environment, results fingerprints, citable flag, control acceptance). Runs are never deleted. A run is citable only if it was made from a clean tree at a tagged commit.

## Cited runs and their reproductions

| Run | Commit | Role | Folder |
|---|---|---|---|
| `e01_2026-12-19_3d14ebc9` | dd75e51 | recorded (E01) | evidence/ |
| `e01_2026-12-19_dd1e5940` | dd75e51 | clean-account reproduction | evidence/clean-account-* |
| `e02_2026-12-19_f85716a1` | 1261f4a | recorded (E02) | evidence/ |
| `e02_2026-12-19_d2b93c95` | 1261f4a | clean-account reproduction | evidence/clean-account-* |
| `e03g_2026-12-19_21682a2f` | 1261f4a | recorded (E03) | evidence/ |
| `e03g_2026-12-19_3a76b5ed` | 1261f4a | clean-account reproduction | evidence/clean-account-* |
| `e04x_2026-12-19_bab29f06` | 1c2e191 | recorded (E04) | evidence/ |
| `e04x_2026-12-19_9aa3f0c0` | 1c2e191 | clean-account reproduction | evidence/clean-account-* |
| `e04-03r2_2026-12-19_97898ae1` | ab1043f | recorded (E04-03) | evidence/ |
| `e04-03r2_2026-12-19_51ad5397` | ab1043f | clean-account reproduction | evidence/clean-account-* |
| `e05p_2026-12-19_347456d7` | 1c2e191 | recorded (E05) | evidence/ |
| `e05p_2026-12-19_cbc14165` | 1c2e191 | clean-account reproduction | evidence/clean-account-* |
| `e06_2026-12-19_0f6c13a4` | 94c85b2 | recorded (E06) | evidence/ |
| `e06_2026-12-19_c1d7ccd7` | 94c85b2 | clean-account reproduction | evidence/clean-account-* |
| `e11_2026-12-19_85b6d9d6` | 3b99dde | recorded (E11) | evidence/ |
| `e11_2026-12-19_3890e338` | 3b99dde | clean-account reproduction | evidence/clean-account-* |
| `e11s-ic04_2026-12-19_a28d0380` | 94e96af | recorded (E11 IC-04) | evidence/ |
| `e11s-ic04_2026-12-19_78a369e2` | 94e96af | clean-account reproduction | evidence/clean-account-* |
| `e12c_2026-12-20_6b0a2e4b` | 86aba3a | recorded (E12C) | evidence/ |
| `e12c_2026-12-20_c9daac75` | 86aba3a | clean-account reproduction | evidence/clean-account-* |
| `e09_2026-12-19_d5c676cb` | c1b2221 | recorded (E09) | evidence/ |
| `e09_2026-12-19_f99710d8` | c1b2221 | clean-account reproduction | evidence/clean-account-* |
| `e07_2026-12-19_1cc043b6` | b7f076e | recorded (E07) | evidence/ |
| `e07_2026-12-19_2cf54731` | b7f076e | clean-account reproduction | evidence/clean-account-* |
| `e16_2026-12-19_6c6d548a` | 335242d | recorded (E16) | evidence/ |
| `e16_2026-12-19_14c32d63` | 335242d | clean-account reproduction | evidence/clean-account-* |
| `e15_2026-12-19_7e517253` | e0cc3ab | recorded (E15) | evidence/ |
| `e15_2026-12-19_96839395` | e0cc3ab | clean-account reproduction | evidence/clean-account-* |
| `e13_2026-12-19_c9ee3329` | 055c390 | recorded (E13) | evidence/ |
| `e13_2026-12-19_18657004` | 055c390 | clean-account reproduction | evidence/clean-account-* |
| `e14_2026-12-19_0be245b6` | cbeed45 | recorded (E14) | evidence/ |
| `e14_2026-12-19_0b3da47e` | cbeed45 | clean-account reproduction | evidence/clean-account-* |
| `e10_2026-12-19_f94db62f` | 523c891 | recorded (E10) | evidence/ |
| `e10_2026-12-19_d621331e` | 523c891 | clean-account reproduction | evidence/clean-account-* |
| `auditc_2026-12-20_4cc6af9f` | 2c6578e | recorded (AUDITC) | evidence/ |
| `auditc_2026-12-20_c7b425b9` | 2c6578e | clean-account reproduction | evidence/clean-account-* |
| `e12_2026-12-19_c86fbea9` | 696bf7d | superseded (E12) | evidence/ |
| `e12_2026-12-19_00ccd6d1` | 696bf7d | superseded reproduction | evidence/clean-account-phase2/ |

Primary-account Phase 2 reproductions (evidence/primary-account-phase2/): e06_75f7111c, e07_7101b144, e09_1ff94874, e10_fd8240bd, e11_21ed5637, e12_4b81aa73, e13_b41d0655, e14_e3874753, e15_11f7b6a7, e16_9536e6ce, all December 19, 2026, each matching its recorded run.

## Phase 1 foundation runs

Citable (Sprint 1 and D5, commits b6c165e and f8c2aa9): tests35, suite, parity, demo, e03, e04, e05 runs in evidence/ and evidence/clean-account/ (tests35_2026-12-19_c18f768d, suite_2026-12-19_85b165a4, baseline_2026-12-19_96bb258f in the clean account).
Not citable, kept as record (commits adf58ea and d94190a, early Sprint 1 attempts): baseline_915b3b05, baseline_b9e6778a, and their tests35, suite, parity, demo, e03, e04, e05 runs. One primary-account Sprint 1 report records a dirty-tree run (sprint1_reproduction_..._run1_dirty-tree.md).
Failed reproduction attempt kept: evidence/clean-account-e12c-attempt1/ (F-REP-05, tool defect; results identical).

## Reproduction reports

| Report | Scope | Result |
|---|---|---|
| sprint1_reproduction_2026-12-19_uchak_primary-account_9fdff0e0.md | Sprint 1 (G02) | PASS |
| phase2_reproduction_2026-12-19_primary-account_7fc69b22.md | Phase 2, primary account | PASS |
| phase2_reproduction_2026-12-19_clean-account_d031dd06.md | Phase 2, clean account | PASS |
| ic04_reproduction_2026-12-19_clean-account_274b2c9e.md | IC-04 | PASS |
| reproduction_e12c_2026-12-20_clean-account_61b37cf4.md | E12C | PASS |
| reproduction_auditc_2026-12-20_clean-account_deab7301.md | AUDITC | PASS |

The Phase 1 clean-account reproduction (D5) report is phase1_reproduction_2026-12-19_clean-account_df9f00a0.md in evidence/clean-account-phase1/.
