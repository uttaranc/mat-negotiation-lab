
## Sprint 14: E13 two firms' gates matching terms (DEV-18; ENG-15), December 19, 2026

Spec docs/specs/E13_implementation.md v1.0 frozen before code (Chapter 11 values: rulebook rb-1.0 signed by both, standard 2.3, 30-day notice and conformance rerun, 30 s window, 0.5 s tolerance, cure days on USNY, 40-negotiation joint test; lab values: Stannard London-funded facilities on GBLO+USNY as the configuration error, 2.0 s reply interval, gateway offsets +0.3 s and -0.2 s, Ed25519 keys registered per firm with revocation times). New: src/matlab/twofirms.py (Registry, Firm with its own names, units, gate, private record, rulebook copy and inboxes; open_session, match, amend, acceptance, resolve_dispute, reconcile, adopt_version), experiments/e13_two_firms.py, tools/run_sprint14.py, tests/test_e13.py (18 tests).

Cloud check: 16 of 16 pass. Chapter 11 joint test: 39 of 40 matched; the 40th, the only London-funded facility, blocked at cure_days on both sides (Stannard GBLO+USNY, Ellery Bay USNY). E13-05 measurement: 800 messages, no private field or word; reply times all 2.0 s, timing classifier 74.0% against a 74.0% base rate (+0.0 pts). Rerun identical. Fault injection: 25 deliberate defects in twofirms.py; 22 caught at first; the three missed (receiver not checking the rulebook fingerprint, a matching record reusable on one side, the send-side field filter off) were each covered by tightening E13-12, E13-01 and E13-05, then caught.

Findings and limits:
- F-E13-01 (real, fixed before any run): Ellery Bay's spread in percent (6.40) normalized to "640.00" bps and Stannard's to "640"; the same value failed to match. Normalization now writes one canonical text for every number. This is the Pellan lesson at the number level: matching compares text, so the normalized form must leave only one way to write a value.
- Both firms run in one process from one codebase; independence is in configuration (names, units, calendars, limits, clocks, keys), not in separate implementations. It cannot show that a real counterparty's systems behave as the rulebook says (Chapter 11).
- Acknowledgment stamps are signed by the receiver's registered key; no external time source.
- Exposure here is a per-firm hold table, not the E07 service; wiring is with E10.
- Competitor-information governance in the pack is not tested here; it belongs to E14.
