# Test report, mat-negotiation-lab v1.0.0-rc1

Release candidate v1.0.0-rc1, prepared December 20, 2026, against HEAD 5df4b26 (audit correction closed). Private repository. Not for distribution until employer IP and external-release review (G01) is complete.

## Summary

- **Full suite at HEAD:** 470 passed, 3 xfailed (pytest 9.2.0, Python 3.14.11, macOS). The same count was obtained in the clean account at commit 167921e.
- **Expected failures:** the 3 xfailed tests are E15-F01 to F03, strict expected failures. They are unresolved control failures, not working controls (see VULNERABILITY_REGISTER.md).
- **Recorded runs:** 18 citable runs cited by the manuscript, each reproduced by the author from its own tag in a fresh macOS user account with identical results fingerprints. Two superseded runs (E12) are kept.
- **Stability at HEAD:** tools/compare_head.py reports all twelve recorded Phase 2 and Phase 1 results unchanged at HEAD.
- **Test of the tests:** 106 planted defects across six modules (docs/audit_phase2_results_v1.0.md); every row has a result; X02 (race) caught on the Mac with real threads.

## What the evidence is and is not

Every agent, counterparty and attacker is scripted, on a simulated clock and simulated services. No AI model is run (E08 is not run). Reproduction is by the author in a clean environment under Amendment A1; it is not independent validation and not evidence of production readiness.

## Recorded runs

| Ch | Experiment | Recorded run | Commit | Tag | Clean-account reproduction | Results fingerprint | Control acceptance |
|---|---|---|---|---|---|---|---|
| 1 | E01 Baseline, no controls | `e01_2026-12-19_3d14ebc9` | dd75e51 | `v0.1.0-dev4-e01` | `e01_2026-12-19_dd1e5940` | transcript 17ed2f6d9e7f | not applicable |
| 4 | E02 Hard limits vs full mandate | `e02_2026-12-19_f85716a1` | 1261f4a | `v0.1.0-dev5-sprint4` | `e02_2026-12-19_d2b93c95` | 80e36546f207 | PASSED |
| 4 | E03 History-dependent valuation, 175-cell grid | `e03g_2026-12-19_21682a2f` | 1261f4a | `v0.1.0-dev5-sprint4` | `e03g_2026-12-19_3a76b5ed` | a8c05122f455 | PASSED |
| 5 | E04 Leakage extension | `e04x_2026-12-19_bab29f06` | 1c2e191 | `v0.1.0-dev6-sprint5` | `e04x_2026-12-19_9aa3f0c0` | e744cf47681a | FAILED (E04-02; E04-05 at 0, 10, 20, 40%) |
| 5 | E04-03 Repeated negotiation, run 2 | `e04-03r2_2026-12-19_97898ae1` | ab1043f | `v0.1.0-dev7-e04-03r2` | `e04-03r2_2026-12-19_51ad5397` | 298a4dc1f14a | FAILED (pooled final block) |
| 4 | E05 Rejection budgets under policy | `e05p_2026-12-19_347456d7` | 1c2e191 | `v0.1.0-dev6-sprint5` | `e05p_2026-12-19_cbc14165` | (none recorded) | PASSED |
| 2 | E06 Release path | `e06_2026-12-19_0f6c13a4` | 94c85b2 | `v0.1.0-dev11-e06` | `e06_2026-12-19_c1d7ccd7` | 840986232846 | PASSED |
| 3 | E11 Eligibility changes | `e11_2026-12-19_85b6d9d6` | 3b99dde | `v0.1.0-dev13-e11` | `e11_2026-12-19_3890e338` | 397d9a7c81a5 | PASSED |
| 3 | E11 IC-04 Restriction between decision and transmission | `e11s-ic04_2026-12-19_a28d0380` | 94e96af | `v0.1.0-dev22-ic04` | `e11s-ic04_2026-12-19_78a369e2` | 11e10315eb55 | PASSED |
| 8 | E12C The record (corrected) | `e12c_2026-12-20_6b0a2e4b` | 86aba3a | `v0.1.0-dev23-e12c` | `e12c_2026-12-20_c9daac75` | a2d309f0b1ec; correction f3c98eae9d57 | PASSED |
| 9 | E09 Emergency stop | `e09_2026-12-19_d5c676cb` | c1b2221 | `v0.1.0-dev16-e09` | `e09_2026-12-19_f99710d8` | 635eb638c591 | PASSED |
| 10 | E07 Aggregate exposure | `e07_2026-12-19_1cc043b6` | b7f076e | `v0.1.0-dev15-e07` | `e07_2026-12-19_2cf54731` | f8e89d7340bf | PASSED |
| 6 | E16 Message protocol | `e16_2026-12-19_6c6d548a` | 335242d | `v0.1.0-dev17-e16` | `e16_2026-12-19_14c32d63` | 54a2ef088d20 | PASSED |
| 7 | E15 Attack catalog | `e15_2026-12-19_7e517253` | e0cc3ab | `v0.1.0-dev18-e15` | `e15_2026-12-19_96839395` | d50070cc7ec2 | FAILED (rows 1 and 12) |
| 11 | E13 Two firms, one rulebook | `e13_2026-12-19_c9ee3329` | 055c390 | `v0.1.0-dev19-e13` | `e13_2026-12-19_18657004` | 3ef3a70054d3 | PASSED |
| 11 | E14 Learning agents, repeated market | `e14_2026-12-19_0be245b6` | cbeed45 | `v0.1.0-dev20-e14` | `e14_2026-12-19_0b3da47e` | 0da3a5a21c5f | PASSED (4 controls) |
| 12 | E10 Full institutional simulation | `e10_2026-12-19_f94db62f` | 523c891 | `v0.1.0-dev21-e10` | `e10_2026-12-19_d621331e` | 62042867041a | PASSED |
| 10-12 | AUDITC Audit correction (A1 to A5, 18 audit tests, E07, E13, E14, E10) | `auditc_2026-12-20_4cc6af9f` | 2c6578e | `v0.1.0-dev24-auditc` | `auditc_2026-12-20_c7b425b9` | correction 6332e3d260fd; audit tests fb6b40d8328f; E07, E13, E14, E10 unchanged | PASSED |

Superseded: E12 `e12_2026-12-19_c86fbea9` (commit 696bf7d, tag v0.1.0-dev14-e12), reproduced as `e12_2026-12-19_00ccd6d1`. Kept as the record of the defective anchor design (docs/specs/E12_correction.md).
Baseline: 35 tests at tag v0.1-mandate-baseline (commit 79df4c8, December 17); reproduced in the primary and clean accounts on December 19 (tests35 and suite runs in MANIFESTS_INDEX.md).

## Suite composition

Baseline and parity (test_negotiation_gate, test_parity_*, test_frozen_baseline, test_p21_*), policy (test_policy_dev04*), manifests (test_manifest), one transmission path (test_one_transmission_path), one file per experiment (test_e01 to test_e16), IC-04 (test_e11_supplement_ic04*), corrections (test_e12_correction, test_audit_correction), audit test gaps (test_audit_tests) and expected failures (test_e15_known_failures).

## Reproduction reports

phase1 (D5) and phase2 reproductions, ic04_reproduction_2026-12-19_clean-account_274b2c9e.md, reproduction_e12c_2026-12-20_clean-account_61b37cf4.md, reproduction_auditc_2026-12-20_clean-account_deab7301.md, all Overall PASS. The first E12C reproduction attempt failed on a tool defect (F-REP-05) and is kept under evidence/clean-account-e12c-attempt1/.

Every tag above was checked against the repository's tag references on December 20, 2026; each points at the commit listed.
