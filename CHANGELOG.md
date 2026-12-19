# Changelog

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
