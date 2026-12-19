# Changelog

## 0.1.0.dev2 (December 19, 2026), Sprint 2 part A (DEV-04)
- Signed policy files in `policy/` (thresholds in cents, prohibited instruments, approver registry, standing authorization) and `tools/sign_policy.py`; keys kept outside the repository.
- New modules: `money` (exact Decimal), `policyfile`, `authority` (internal PROHIBITED tier), `approvals` (eight-field records, fingerprints, durable release records, EC-01), `budgets` (atomic, durable, idempotent rejection budgets), `messages` (neutral counterparty messages, EC-02).
- Tests P-01 to P-20 (`tests/test_policy_dev04.py`, 69 cases).
- F-S1-02 fixed: report names include the run ID. Python floor raised to 3.11 (D5).
- Not yet wired into the gate or router; P-21 is part B.

## 0.1.0.dev1 (December 19, 2026), Sprint 1 in progress
- Frozen baseline in `baseline/` with SHA-256 hashes; originals unchanged (gate 301091b48c01f5c4..., tests ae735e232fe3c5c3..., matching 0.1.0).
- Modular package `src/matlab/` split mechanically from `negotiation_gate.py`; no behavior change.
- Parity tests: the 35 baseline tests against the package; E03 to E05 and demo output identical under both.
- Run-manifest generator and evidence register (`tools/manifest.py`, DEV-10, EC-03) with tests.
- Sprint 1 reproduction runner (`tools/reproduce_sprint1.py`).
- Chapter map updated to the final chapter numbering; tracker records Sprint 1 status.

## 0.1.0 (December 17, 2026)
- Gate, history store, inbound filter, outbound router and signed rules from the December 16 reference implementation (unchanged; SHA-256 301091b48c01f5c4...).
- 35 tests (unchanged; SHA-256 ae735e232fe3c5c3...).
- New: experiments E03, E04, E05 with first results.
