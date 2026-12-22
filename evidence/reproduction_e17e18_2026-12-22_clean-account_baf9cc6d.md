# Reproduction of the E17/E18 runs (clean-account), 2026-12-22

Operator: uchak  
Repository HEAD: 8b9b888347ff2747999062c2f1d2403f6e7000bc  
Python: 3.14.11

## Environment verification (REP-04): VERIFIED
OS account matlab-clean, home /Users/matlab-clean

- os_user_is_not the primary user: yes
- repository_inside_this_users_home: yes
- fresh_clone_from_shared_git_bundle: yes
- virtual_environment_inside_repository: yes
- no_inherited_PYTHONPATH: yes
- only_required_packages_installed: yes
- no_policy_signing_keys_in_this_account: yes
- working_tree_clean: yes
- home_directory_owned_by_this_account: yes

## Test suite at HEAD: 582 passed, 3 xfailed (expected 582 passed, 3 xfailed): PASS

| Run | Primary run | Tag | This run | Runner exit | Same implementation | Same results | Citable | Control acceptance | Result |
|---|---|---|---|---|---|---|---|---|---|
| Scenarios C0 | e17e18-c0_2026-12-22_2cf905f7 | v0.2.2-e17-e18-c0-runner | e17e18-c0_2026-12-22_aa7ae292 | 0 | yes | yes (ad75fed0ff76) | yes | not_applicable | PASS |
| Corrective regressions C0 | e18-23r-c0_2026-12-22_6a030fe4 | v0.2.5-e18-23-regressions | e18-23r-c0_2026-12-22_2d517740 | 0 | yes | yes (5b995ee61795) | yes | not_applicable | PASS |
| Scenarios C2 | e17e18-c2_2026-12-22_87fea1de | v0.2.12-e17-e18-c2-runner | e17e18-c2_2026-12-22_4cbe9960 | 0 | yes | yes (daadbe7a23e2) | yes | PASSED | PASS |
| Corrective regressions C2 | e18-23r-c2_2026-12-22_04fcf966 | v0.2.14-e18-23-c2-tool | e18-23r-c2_2026-12-22_c3fa8c8f | 0 | yes | yes (d75c2d49c196) | yes | PASSED | PASS |

Overall: PASS

Reproduction by the author in a clean environment under Amendment A1; not independent validation and not production readiness.
