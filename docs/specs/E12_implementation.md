# E12 The record, replay and tamper detection: implementation Specification v1.0 (FROZEN)

Frozen December 19, 2026, before any E12 code ran. Home chapter: 8. Plan: DEV-15, Sprint 9; ENG-10, ENG-11. The test list E12-01 to E12-19 is fixed verbatim in docs/specs/E12.md. Mechanisms trace to the locked Chapter 8 Build notes "One entry in the record" and "Replay", and to the Chapter 8 prose on time, offer states, inputs, anchors, reconciliation and views.

## Values Chapter 8 leaves to the agreement or the firm (lab values, illustrative)

| Value | Lab value | Source |
|---|---|---|
| Timing tolerance either side of an offer's expiry | 0.5 s | Ch 8: "within a tolerance the agreement sets"; must contain 29.8 and 30.2 for a 30 s window (E12-03) |
| Clock drift limit against the outside reference | 0.1 s | Ch 8: "monitored for drift"; value not printed |
| Anchor interval to the compliance archive | 300 s | Ch 8: "every five minutes" |
| Offer window | 30 s | Ch 2 message types |

The record module does not import the release desk or the gate; it records what they decide. A lab gate decision function (score from the Chapter 4 block_score, verdict against the minimum) is registered as build "gate-lab-1" with a fingerprint of its source and configuration.

## Record (src/matlab/ledger.py)

- Entry: seq (no gaps, no repeats), prev, negotiation_id, kind (MESSAGE_IN, MESSAGE_OUT, GATE_DECISION, RELEASE_CHECK, WINDOW_DECISION, NEGOTIATOR, VIEW, ACCESS), edge_time for messages or decision_time for decisions from the same synchronized clock, prompted_by, inputs copied in full or referenced as {version, fingerprint} of an immutable versioned store, build {id, fingerprint}, decision, hash.
- Rejected, quarantined and holding messages are recorded like any other (E12-01).
- Anchors: the head fingerprint and seq are written to a separate write-once store the record's keepers cannot alter. Verification reports anchored and unanchored entries and an overdue anchor; unanchored entries are never reported as independently verified (E12-16).
- Verify: per-entry hash and prev (E12-08), seq continuity (E12-11), and for anchored entries the anchor's fingerprint at its seq, which catches a rewritten chain and a truncated end (E12-09, E12-10).
- Interrupted writes leave a partial entry; reconciliation with the independent gateway log and approval signatures finds missing events and partial writes (E12-18).

## Time and windows (ENG-11)

- Edge clock with drift monitor: drift beyond 0.1 s raises an alert and every entry stamped while it lasts is marked (E12-12).
- Window decision from the edge stamp only; a service read time is recorded and never decides. Within the 0.5 s tolerance of expiry, the case is also sent to a person (E12-03).
- Offer states accepted, expired, unresolved. Expired only when the edge record for the window is complete and reconciled and shows no acceptance in the window and none pending. Otherwise unresolved, and an unresolved offer blocks a conflicting replacement (E12-15).

## Replay

As the Chapter 8 pseudocode: verify the chain to the latest anchor, report anchored and unanchored, disconnect live services (the versioned store's live side is deleted), use recorded negotiator output without re-running anything (E12-05), load each build by fingerprint (missing or altered: NOT_REPLAYABLE, never clean; E12-17), check each input's fingerprint (missing: MISSING, never filled from current data; altered: integrity failure even if the decision matches; E12-07), recompute and compare verdict, score and reason exactly (E12-06).

## Views and access

Views defined in advance: counterparty (its own messages' type, terms and edge times only), internal audit (scoped by an access grant), approver review (the Chapter 2 screen). Every view produced is recorded with requester, approver, content fingerprint and time (E12-13, E12-14). Requests outside a grant are refused and recorded (E12-19).

## Acceptance

All 19 deterministic and must pass. Simulated clock, gateway and storage; not AI models; says nothing about any firm's storage, clocks or retention rules.
