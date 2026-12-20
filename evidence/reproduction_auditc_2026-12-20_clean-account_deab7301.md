# Reproduction of auditc_2026-12-20_4cc6af9f (clean-account), 2026-12-20

Operator: uchak  
Repository HEAD: 167921e18104cbae281adb7fefab81bb9599678c  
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

## Test suite at HEAD: 470 passed, 3 xfailed (expected 470 passed, 3 xfailed): PASS

| Primary run | Tag | This run | Runner exit | Same implementation | Same results | Citable | Control acceptance | Result |
|---|---|---|---|---|---|---|---|---|
| auditc_2026-12-20_4cc6af9f | v0.1.0-dev24-auditc | auditc_2026-12-20_c7b425b9 | 0 | yes | yes (correction_sha256, audit_tests_sha256, e07_results_sha256, e13_results_sha256, e14_results_sha256, e10_results_sha256) | yes | PASSED | PASS |

Overall: PASS

Reproduction by the author in a clean environment under Amendment A1; not independent validation and not production readiness.
