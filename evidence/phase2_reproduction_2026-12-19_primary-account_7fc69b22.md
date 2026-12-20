# Phase 2 reproduction (primary-account), 2026-12-19

Operator: uchak  
Repository HEAD: 13af16c05fc7773f2562c2de0a809c4ab7718203  
Python: 3.14.11

## Environment verification (REP-04): VERIFIED
OS account uchak (effective uid), home /Users/uchak; environment variables said uchak

- os_user_is_the primary user: yes
- home_directory_owned_by_this_account: yes

## Test suite at HEAD: 418 passed, 3 xfailed (expected 418 passed, 3 xfailed): PASS

## Runs, each replayed in a worktree at its own tag

| Experiment | Primary run | Tag | This run | Runner exit | Same implementation | Same result | Citable | Control acceptance | Result |
|---|---|---|---|---|---|---|---|---|---|
| E06 | e06_2026-12-19_0f6c13a4 | v0.1.0-dev11-e06 | e06_2026-12-19_75f7111c | 0 | yes | yes | yes | PASSED | PASS |
| E11 | e11_2026-12-19_85b6d9d6 | v0.1.0-dev13-e11 | e11_2026-12-19_21ed5637 | 0 | yes | yes | yes | PASSED | PASS |
| E12 | e12_2026-12-19_c86fbea9 | v0.1.0-dev14-e12 | e12_2026-12-19_4b81aa73 | 0 | yes | yes | yes | PASSED | PASS |
| E07 | e07_2026-12-19_1cc043b6 | v0.1.0-dev15-e07 | e07_2026-12-19_7101b144 | 0 | yes | yes | yes | PASSED | PASS |
| E09 | e09_2026-12-19_d5c676cb | v0.1.0-dev16-e09 | e09_2026-12-19_1ff94874 | 0 | yes | yes | yes | PASSED | PASS |
| E16 | e16_2026-12-19_6c6d548a | v0.1.0-dev17-e16 | e16_2026-12-19_9536e6ce | 0 | yes | yes | yes | PASSED | PASS |
| E15 | e15_2026-12-19_7e517253 | v0.1.0-dev18-e15 | e15_2026-12-19_11f7b6a7 | 0 | yes | yes | yes | FAILED | PASS |
| E13 | e13_2026-12-19_c9ee3329 | v0.1.0-dev19-e13 | e13_2026-12-19_b41d0655 | 0 | yes | yes | yes | PASSED | PASS |
| E14 | e14_2026-12-19_0be245b6 | v0.1.0-dev20-e14 | e14_2026-12-19_e3874753 | 0 | yes | yes | yes | PASSED | PASS |
| E10 | e10_2026-12-19_f94db62f | v0.1.0-dev21-e10 | e10_2026-12-19_fd8240bd | 0 | yes | yes | yes | PASSED | PASS |

## Unresolved control failures (citable evidence that the control fails; not passes)

- E15: row01_floor_mapping
- E15: row12_holding_frequency

Overall: PASS

Wall-clock timings are measured in each environment, not compared (EC-04). Reproduction by the author in a
clean environment under Amendment A1; not independent third-party validation and not production readiness.
Differences are findings, not reasons to rerun.
