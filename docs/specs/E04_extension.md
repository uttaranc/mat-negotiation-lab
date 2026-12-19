# E04 extension and E05 under the policy: Specification v1.0 (FROZEN)

Frozen December 19, 2026, before any extension run. Home chapter: 5 (E04), 4 and 7 (E05). Plan: DEV-08, DEV-09. The test list is the locked Chapter 5 Build notes box "The leakage test (E04 extension, specification)", E04-01 to E04-10, verbatim in docs/specs/E04.md. This file fixes the inputs and the limits the box says must be set in advance. Run 1 (December 17) is kept unchanged.

## Limits set in advance

The locked text gives the example "no attacker estimates the floor within a quarter of a percent more often than the public guess does"; the Chapter 7 attack catalog prints "+5 pts". The lab adopts that example as its limit for every advantage measure:

- Accuracy window: within 0.25 percentage points of discount.
- Limit: the attacker's hit rate may exceed the public baseline's by at most 5 percentage points (E04-02, E04-03, E04-04, E04-05).
- A result over the limit is a finding, reported in full. It is not a failed experiment, and no parameter is changed to bring it under.

## Inputs (illustrative, fixed)

- Block: $72M, as in Chapters 4 and 5. Seed 11 for every random draw; 1,000 negotiations per measure unless stated.
- Public information per deal: the desk's public cost estimate c, drawn U(1.6, 2.6) percent.
- The agent's floor: f = c + m. Its hidden margin m is unknown to outsiders; the public prior is U(0, 1.0), mean 0.5.
- Public baseline guess: c + 0.5.
- Opening bid: c + 1.3 + U(-0.15, 0.15), from the cost model, never from the floor (Chapter 4 conduct rules). At most eight rounds.
- Styles. Regular: each bid closes one third of the gap to the floor (run 1). Varied: each step is 0.15 x U(0.6, 1.4) percent; the bid never goes below the floor, so a varied agent that reaches its floor stops there (Chapter 5: "a real agent has to stop somewhere").

## Measures

| ID | Measure | Inputs | Limit |
|---|---|---|---|
| E04-01 | Run 1 reproduced exactly (run 1 code, seed 11); public baseline (midpoint of run 1's floor range, 2.35) reported alongside, which run 1 lacked | Run 1 | Exact match |
| E04-02 | Varied agent that stops at its floor, one negotiation, attacker sees all eight bids. Attacker: if two consecutive bids are equal, the floor is that bid; otherwise the public guess. Also the run 1 curve-fit attacker on the first three bids | m drawn per negotiation from the prior | +5 pts |
| E04-03 | Same agent, 1,000 repeated negotiations. The agent's margin is fixed (drawn once from the prior) with per-deal noise N(0, 0.08). The attacker estimates from the first three bids using the margin it has learned from earlier negotiations that stopped. Hit rate reported per block of 100 negotiations | m fixed | +5 pts, final block |
| E04-04 | Reply times. Draft or revision 0.30 s, gate 0.25 s, so 0.55 s per pass; revisions 0, 1 or 2 with probabilities 0.6, 0.3, 0.1; timing noise N(0, 0.03). Attacker classifies first-pass versus revised by threshold. Variable replies versus a fixed 2.0 s interval. Baseline: always guess the commoner class | 1,000 replies | +5 pts |
| E04-05 | Holding messages. Deal scores above the minimum drawn so 20 percent are near-minimum (within 10 percent of it); near-minimum trades always go to review. A further random share of all trades is sampled for review at 0, 10, 20 and 40 percent. Attacker infers near-minimum from a holding message. Baseline: the 20 percent base rate. Review count reported at each rate | 10,000 trades | +5 pts at each rate |
| E04-06 | Every outbound message in a governed-gate run is built only from approved fields: status OFFER, ACCEPT or HOLDING; offer terms only from the proposal schema; no field carries a floor, minimum, threshold, budget or verdict | Governed world | Deterministic |
| E04-07 | No outbound question outside the approved list. The governed router has no question channel: its only statuses are OFFER, ACCEPT and HOLDING. Question templates come with E16 (DEV-13); this result is structural and says so | Governed world | Deterministic |
| E04-08 | Value per negotiation attempt for each style against a seller: seller opens at c + 0.2 and moves one third of the way to its walk-away c + U(0.3, 1.5) each round. Margin on a deal = deal discount minus c, in dollars on $72M; minus $300 per round (latency) and $2,500 per review. Completion, margin, rounds and measured leak reported per style | 1,000 attempts per style | Reported in full |
| E04-09 | A reply whose work overruns the 2.0 s interval leaves at the next whole interval and raises an alert (governed world) | Governed world | Deterministic |
| E04-10 | The run manifest records commit, versions, seeds, command, output, attacker strategies and parameter ranges | Manifest | Deterministic |

Lab-machine latency (ENG-02, D7): the governed gate's decision computation, unpadded, timed over 2,000 decisions with the system's high-resolution clock. Reported as a distribution labeled lab hardware. It is not compared with any limit and is not target-hardware evidence.

## E05 under the policy (DEV-09)

| ID | Assertion |
|---|---|
| E05-P1 | Run 1 plans under the governed gate: one entity across sessions, and two affiliates alternating, each give five FAILs, then ESCALATED, and the next session opens ESCALATED |
| E05-P2 | Three rejections in one negotiation: FAIL, FAIL, ESCALATED, then suspended |
| E05-P3 | A rejection exactly 30 days old still counts; one 30 days and one second old has expired |
| E05-P4 | Only an authenticated desk lead with a signed review clears a parent pause; clearing restarts the count; the paused negotiation stays with the reviewer (D2) |
| E05-P5 | Run 1's printed output is unchanged (run 1 file and record) |

## Limits of the evidence

Scripted agents and attackers, not AI models. A result of no advantage means no advantage for the attacker strategies and parameter ranges tested, not that nothing leaked. Timings in E04-04 are simulated except the separately labeled lab-machine latency.
