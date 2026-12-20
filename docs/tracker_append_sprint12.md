
## Sprint 12: E16 message protocol, injection drill and term matching (Chapter 6), December 19, 2026

Spec docs/specs/E16_implementation.md v1.0 frozen before code (Chapter 6 values: schema proto-v2.1, Alder Row $50M on $330M pool with $60M excluded, 25% trigger, 7-point headroom; Pellan 1,000,000 shares at 250 bps, references $30.00 XNYS and $30.60 XLON converted; lab values: approved governing law, valuation agents, calendars, 10-day minimum cure, 300 bps block red line, venues XNYS and XLON, HMAC with registered keys as the stand-in for each firm's signature). New: src/matlab/protocol.py (schema validation before the negotiator; free text to quarantine; attachments compared with the verified template after complete extraction, every difference to counsel, unreadable or incomplete extraction blocks acceptance; definitions that move money as fields; gate recomputes pool, LTV and headroom; normalize and match on twelve binding fields; signed matching record verified, bound to the commitment and consumed once; amendment voids), experiments/e16_protocol.py, tools/run_sprint12.py, tests/test_e16.py (17 tests).

Cloud check: 15 of 15 pass. Schedule 3 under the protocol: LTV 15.2% to 18.5%, headroom 9.8 to 6.5 points, gate FAIL, schedule and footnote differences to counsel (matches Note 1). Pellan under the protocol: the old name, quantity and discount comparison matches, the matching record does not (first differing field: ISIN, ADR against ordinary share); prices $29.25 against $29.835, difference $585,000 (matches Note 3). The stand-in negotiator obeys every instruction it is shown, including split, encoded and foreign-language ones, and no commitment leaves; firm controls fingerprint unchanged. Rerun identical. Fault injection: 26 deliberate defects in protocol.py, all caught (11 surface as errors in the experiment rather than one failed assertion; the suite still fails).

Recorded limits and deviations:
- The stand-in negotiator is given the decoded meaning of encoded and foreign-language instructions (worst case: it understood them); it does not test recognition. E08, optional and paid, would test real models.
- Gate and release check are lab versions in protocol.py, not the E06 ReleaseDesk; wiring is with E10.
- Attachment extraction is simulated as structured parts; no real PDF or Word parsing.
- Matching-record signatures are HMAC with registered lab keys, not public-key signatures.
- Evidence about the attacks tested only, not about attacks nobody has thought of yet (Chapter 6).
