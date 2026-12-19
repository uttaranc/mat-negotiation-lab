
## Sprint 9: E12 record, replay and tamper detection (DEV-15; ENG-10, ENG-11), December 19, 2026

Spec docs/specs/E12_implementation.md v1.0 frozen before code (lab values: tolerance 0.5 s, drift limit 0.1 s, anchor interval 300 s, 30 s window). New: src/matlab/ledger.py (record entries with seq, prev, edge or decision stamp, prompted_by, inputs copied or versioned, build fingerprint; write-once anchors; verify; reconciliation with the gateway log and approvals; window decision from the edge stamp only; offer states ACCEPTED, OPEN, EXPIRED, UNRESOLVED; replay per the Chapter 8 pseudocode; views and recorded refusals), experiments/e12_record.py, tools/run_sprint9.py, tests/test_e12.py.

Cloud check: 19 of 19 pass; replay with live services deleted reproduced 3 of 3 decisions exactly; rerun identical. Fault injection (9 deliberate defects in ledger.py) each caught: service read time deciding the window (E12-03), no anchor check (E12-09, 10, 16), build fingerprint unchecked (E12-07), unresolved treated as expired (E12-15), no sequence check (E12-11, 18), reasons in the counterparty view (E12-13), refusals unrecorded (E12-19), drift unmarked (E12-12), live services not disconnected (E12-06; with fill-from-current also E12-07, 17).

Recorded limits and deviations:
- F-E12-01 (design note, not a defect): filling a missing input from current data is prevented first by disconnecting live services; the missing-input check is the second barrier. Both are tested.
- The record module is not yet wired into the router and release desk; E12 records a scripted Copperline-style negotiation built from the same gate scoring (block_score in gate.py, fingerprinted with the build). Wiring is with E10.
- Build fingerprints are taken from each build's source text plus the gate.py file hash, not from compiled code.
- Anchors are simulated write-once storage in the same process; no external time-stamping service. E12 says nothing about any firm's storage, clocks or retention rules.
