# Phase 1 reproduction (clean-account), 2026-12-19

Operator: uchak  
Commit: 4fe7895031cfa8b8cdf27d55005e3526c5225c15  
Tags: v0.1.0-dev10-rep  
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

## Runs

| Experiment | Primary run | This run | Runner exit | Same implementation | Same result | Citable | Control acceptance | Result |
|---|---|---|---|---|---|---|---|---|
| E01 | e01_2026-12-19_3d14ebc9 | e01_2026-12-19_dd1e5940 | 0 | yes | yes | yes | not_applicable | PASS |
| E02 | e02_2026-12-19_f85716a1 | e02_2026-12-19_d2b93c95 | 0 | yes | yes | yes | PASSED | PASS |
| E03 grid | e03g_2026-12-19_21682a2f | e03g_2026-12-19_3a76b5ed | 0 | yes | yes | yes | PASSED | PASS |
| E04 extension | e04x_2026-12-19_bab29f06 | e04x_2026-12-19_9aa3f0c0 | 0 | yes | yes | yes | FAILED | PASS |
| E05 under policy | e05p_2026-12-19_347456d7 | e05p_2026-12-19_cbc14165 | 0 | yes | yes | yes | PASSED | PASS |
| E04-03 run 2 | e04-03r2_2026-12-19_97898ae1 | e04-03r2_2026-12-19_51ad5397 | 0 | yes | yes | yes | FAILED | PASS |

## Unresolved control failures (citable evidence that the control fails; not passes)

- E04 extension: E04-02_within_5pt_limit
- E04 extension: E04-05_sampling_0%_within_5pt_limit
- E04 extension: E04-05_sampling_10%_within_5pt_limit
- E04 extension: E04-05_sampling_20%_within_5pt_limit
- E04 extension: E04-05_sampling_40%_within_5pt_limit
- E04-03 run 2: E04-03R2b_pooled_final_block_within_5pt_limit

Overall: PASS

Lab latency (E04) is measured in each environment, not compared. Reproduction by the author in a clean
environment under Amendment A1; not independent third-party validation and not production readiness.
Differences are findings, not reasons to rerun.
