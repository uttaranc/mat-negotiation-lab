# E12 Correction: defects in the committed record module (Specification v1.0, FROZEN)

Frozen December 20, 2026, before any fix. Source: a review of the committed src/matlab/ledger.py (Sprint 9, commit 696bf7d) carried out in a separate conversation; each finding was confirmed against the committed code before this spec. docs/specs/E12.md and docs/specs/E12_implementation.md are unchanged. The recorded E12 run e12_2026-12-19_c86fbea9 and its clean-account reproduction e12_2026-12-19_00ccd6d1 stand as the record of what the defective code did.

| Check | Defect | Pass if |
|---|---|---|
| C1 (F-E12-01) | Anchors are a list on the record object, so the record's keepers can rewrite the chain and the anchor together and verification passes | Anchors live in a separate append-only archive the record cannot alter; editing what the record exposes changes nothing; a full rewrite of the chain after an anchored entry fails verification |
| C2 (F-E12-02) | The unanchored count is computed from sequence numbers | The count of unanchored entries is the number of entries after the last anchored entry, also when the anchored stretch has a gap |
| C3 (F-E12-03) | Replay of a decision with no recorded build raises an error | Reported NOT_REPLAYABLE; replay is not clean; no error |
| C4 (F-E12-04) | Anchoring an empty record raises an unhelpful error | Refused with a clear ValueError, nothing written to the archive |
| C5 (F-E12-05, F-E12-06) | The counterparty view carries message_id, which the frozen spec does not list (type, terms and edge times only); the E12-13 test checked against the code's own field list | Every counterparty view row has exactly the spec's fields: type, terms, edge_time |

Experiment changes required by these fixes, made in experiments/e12_record.py and recorded: E12-13 checks the view against the spec's field set, not the code's; E12-16 simulates a missing archive and a failed anchor through the archive, since the record can no longer alter anchors.

Acceptance: C1 to C5 fail against commit 696bf7d's ledger.py and pass after the fix; E12-01 to E12-19 pass; tools/compare_head.py shows E12 different (expected) and every other recorded result unchanged; a new citable E12 run is recorded and reproduced in the clean account.
