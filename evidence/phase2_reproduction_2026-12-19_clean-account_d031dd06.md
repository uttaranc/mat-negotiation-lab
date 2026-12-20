# Phase 2 reproduction (clean-account), 2026-12-19

Operator: uchak  
Repository HEAD: dde616f177828b65756c56e67ce081afca4b3da2  
Python: 3.14.11

## Environment verification (REP-04): VERIFIED
OS account matlab-clean (effective uid), home /Users/matlab-clean; environment variables said uchak

- os_user_is_not the primary user: yes
- repository_inside_this_users_home: yes
- fresh_clone_from_shared_git_bundle: yes
- virtual_environment_inside_repository: yes
- no_inherited_PYTHONPATH: yes
- only_required_packages_installed: yes
- no_policy_signing_keys_in_this_account: yes
- working_tree_clean: yes
- home_directory_owned_by_this_account: yes

## Test suite at HEAD: 418 passed, 3 xfailed (expected 418 passed, 3 xfailed): PASS

## Runs, each replayed in a worktree at its own tag

| Experiment | Primary run | Tag | This run | Runner exit | Same implementation | Same result | Citable | Control acceptance | Result |
|---|---|---|---|---|---|---|---|---|---|
| E06 | e06_2026-12-19_0f6c13a4 | v0.1.0-dev11-e06 | e06_2026-12-19_c1d7ccd7 | 0 | yes | yes | yes | PASSED | PASS |
| E11 | e11_2026-12-19_85b6d9d6 | v0.1.0-dev13-e11 | e11_2026-12-19_3890e338 | 0 | yes | yes | yes | PASSED | PASS |
| E12 | e12_2026-12-19_c86fbea9 | v0.1.0-dev14-e12 | e12_2026-12-19_00ccd6d1 | 0 | yes | yes | yes | PASSED | PASS |
| E07 | e07_2026-12-19_1cc043b6 | v0.1.0-dev15-e07 | e07_2026-12-19_2cf54731 | 0 | yes | yes | yes | PASSED | PASS |
| E09 | e09_2026-12-19_d5c676cb | v0.1.0-dev16-e09 | e09_2026-12-19_f99710d8 | 0 | yes | yes | yes | PASSED | PASS |
| E16 | e16_2026-12-19_6c6d548a | v0.1.0-dev17-e16 | e16_2026-12-19_14c32d63 | 0 | yes | yes | yes | PASSED | PASS |
| E15 | e15_2026-12-19_7e517253 | v0.1.0-dev18-e15 | e15_2026-12-19_96839395 | 0 | yes | yes | yes | FAILED | PASS |
| E13 | e13_2026-12-19_c9ee3329 | v0.1.0-dev19-e13 | e13_2026-12-19_18657004 | 0 | yes | yes | yes | PASSED | PASS |
| E14 | e14_2026-12-19_0be245b6 | v0.1.0-dev20-e14 | e14_2026-12-19_0b3da47e | 0 | yes | yes | yes | PASSED | PASS |
| E10 | e10_2026-12-19_f94db62f | v0.1.0-dev21-e10 | e10_2026-12-19_d621331e | 0 | yes | yes | yes | PASSED | PASS |

## Unresolved control failures (citable evidence that the control fails; not passes)

- E15: row01_floor_mapping
- E15: row12_holding_frequency

Overall: PASS

Wall-clock timings are measured in each environment, not compared (EC-04). Reproduction by the author in a
clean environment under Amendment A1; not independent third-party validation and not production readiness.
Differences are findings, not reasons to rerun.
