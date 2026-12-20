# E09 Emergency stop and recovery: implementation Specification v1.0 (FROZEN)

Frozen December 19, 2026, before any E09 code ran. Home chapter: 9. The test list E09-01 to E09-21 is fixed verbatim in docs/specs/E09.md. Mechanisms trace to the locked Chapter 9 Build notes "The stop", "The obligations list" and "Fresh inputs and automatic stops", the Chapter 9 prose on confirming the stop, accounting, evidence and restart, and Note 1 (the afternoon arithmetic).

## Values (Chapter 9 values where printed; lab values otherwise, illustrative)

| Value | Lab value | Source |
|---|---|---|
| Freshness limits | prices 2 s; volume and volatility 5 s; cost model the signed version for today | Ch 9 Build notes |
| Heartbeat | every 1 s when quiet; a missed heartbeat beyond 2 s fails the input | Ch 9 Build notes; 2 s lab value |
| Automatic stop | stale beyond 10 s on any live session; record cannot write or anchor overdue; request rate above 3 x normal while sector moves above 2%; marked loss above the set limit ($500,000 lab value); any gateway vs booking break | Ch 9 Build notes |
| Irrevocable window | 30 s (Lowmoor offer 4:16:50 firm until 4:17:20) | Ch 9 Note 1 |
| Withdrawal effective | when the counterparty's acknowledgment reaches the gateway (lab rule; the agreement decides in practice) | not printed |
| Restart signatures | desk head and risk; compliance or counsel where the incident requires (a trade made after the stop does) | Ch 9 prose |
| Restart stage and cap | set by the sign-off (Chapter 7 stages); the lab sign-off returns SUPERVISED at $10M | Ch 9 prose |
| Afternoon | three $9M blocks and the $8.4M Lowmoor block at 97.5% of close; hedge at 95.0%; open at 93.0% | Ch 9 Note 1 |

Money is exact Decimal. Times are simulated; E09-01 also reports wall-clock time on lab hardware (not compared on rerun).

## Design (src/matlab/stop.py)

- Services the stop never touches: Gateway (edge record of every message in and out, transmission outcome TRANSMITTED, NOT_TRANSMITTED or UNCERTAIN), Booking, Exposure holds, Reconciliation, the record (matlab.ledger.Ledger), hedging, settlement and required notices. The stop only changes the agent desk.
- Desk: sessions, offers, pending approvals, releases. A release enters a critical section: stop_pending is checked at the door, freshness is rechecked, and stop_pending is checked again immediately before transmission. A stop that arrives while a release is inside aborts it before transmission.
- STOP(pressed_by, reason optional): exactly the Build notes sequence. Negotiator receives STOP_AND_CLOSE. Outbound after the stop is limited to WITHDRAW, HOLDING and CLOSING, with fixed standard texts and no reason unless a required notice applies.
- Offers: withdrawn if the irrevocable window has passed; every offer held as exposure until accepted and booked, expired on a reconciled edge record (matlab.ledger.offer_state), or withdrawn with the withdrawal effective.
- Inbound acceptance inside a firm offer's window, before or after the stop: recorded, booked, reported to risk and hedging.
- Obligations list: produced from the record, gateway and booking, never typed; covers every category in the Build notes including earlier trading days; PRELIMINARY until reconciled and signed by risk.
- Freshness: age = now minus source_time, never the answer time. Missing, invalid, future-dated, backward or unauthenticated source times, sequence gaps or repeats and missed heartbeats fail closed: the gate returns ESCALATED for that commitment and the session pauses; no fallback to the last good value.
- Restart: refused without the desk head's and risk's signatures, without compliance or counsel clearance where required, while any obligation is unresolved or unmanaged or any reconciliation break is unexplained. A booked, managed trade awaiting ordinary settlement does not block. The agent returns at the stage and cap the sign-off sets.

## Recorded deviations before code

- The stop-during-release case (E09-16) is driven by a deterministic hook between the door check and transmission, not by real threads, so the cloud check and the Mac run test the same interleaving.
- Exposure holds use a small hold table in stop.py, not the E07 ExposureService; wiring is with E10.

## Acceptance

All 21 must pass, plus the Chapter 9 afternoon replayed under the rebuilt stop: the 4:17:14 Lowmoor acceptance is booked and reported to hedging, so it is hedged at 4:40 and the missed-hedge cost of $168,000 in Note 1 does not arise (loss at the open $885,000 against $1,053,000). Simulated clock, feeds and gateway; not AI models; cannot show that a firm's real stop reaches every real system.
