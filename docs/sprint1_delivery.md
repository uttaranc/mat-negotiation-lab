# MAT Negotiation Laboratory: Sprint 1 delivery (December 19, 2026)

## Preliminary run results (cloud workspace; not G02 evidence)

| Check | Result |
|---|---|
| 35 baseline tests (Python 3.12.16, unittest runner) | 35 run, 0 failures, 0 errors |
| README demo | PASS at 222,410.96; FAIL at 78,410.96; audit chain verifies |
| E03 | Byte-identical to the December 17 record |
| E04, seed 11 | Byte-identical to the December 17 record |
| E05 | Byte-identical to the December 17 record |
| Code versus the 0.1.0 changelog hashes | Gate 301091b48c01f5c4..., tests ae735e232fe3c5c3...: match |
| Parity: the 35 tests against the new package | 35 run, 0 failures, 0 errors |
| Parity: E03 to E05 and demo output | Identical |

Not citable. These runs happened before the manifest generator existed, used the session copy rather than a clean clone, and used unittest because pytest is unavailable in the cloud workspace. One defect was found and fixed during the check: the first module split dropped the decorator lines above dataclasses. The parity run caught it before any file was written.

## Code delivered

- `baseline/`: frozen copies of the gate, tests, experiments and results, with SHA-256 hashes
- `src/matlab/`: the modular package, split mechanically, with no behavior change
- `tools/manifest.py`: run manifests and the SQLite evidence register (EC-03)
- `tools/reproduce_sprint1.py`: one command for every Sprint 1 check, each with its own manifest
- Tests: `test_parity_baseline_suite.py` (35), `test_parity_outputs.py` (5), `test_frozen_baseline.py` (9), `test_manifest.py` (4)
- README, CHANGELOG, chapter map and engineering tracker updated

## To close G02 (on the Mac)

Follow `docs/clean_account_reproduction.md` (Amendment A1): commit and tag, run in your usual account, export a git bundle to /Users/Shared, then clone the tag and run again in a fresh macOS user account. Both reports must say PASS from the same tag. Nothing runs on GitHub's machines.
