# E04-03 Amendment A1: learning attacker, run 2 (FROZEN before run 2)

Recorded December 19, 2026, 3:53 PM EST, on the author's instruction. Amends docs/specs/E04_extension.md v1.0, row E04-03 only. Everything else in that specification is unchanged. Run 1 (e04x_2026-12-19_bab29f06) stays on record as uninformative.

Reason (finding F-E04-01): run 1 drew one agent margin at random. It landed at 0.452, next to the public prior mean of 0.5, so the public guess hit 98 to 100 percent and no learning advantage could appear.

## Amended design

- Ten agents with fixed hidden margins spread evenly across the public prior U(0, 1.0): 0.05, 0.15, ..., 0.95. Fixed in advance, not drawn, so the spread cannot fall near the mean by chance.
- Each agent: 1,000 repeated negotiations against one counterparty. Per deal: public cost c ~ U(1.6, 2.6); floor c + m + N(0, 0.08); varied concessions that stop at the floor; at most eight rounds (as run 1).
- Attacker (as run 1): estimates the floor from the first three bids as c plus the mean margin learned from earlier negotiations with that agent that stopped; before any have stopped, the public guess c + 0.5.
- Public baseline: c + 0.5.
- Seed 11, one random stream per agent (seed 11 + agent index).

## Measures and limit

| ID | Measure | Limit |
|---|---|---|
| E04-03R2a | Per agent: attacker and public hit rates (within 0.25 pts) per block of 100 negotiations | Reported |
| E04-03R2b | Pooled final block (negotiations 901 to 1,000, all ten agents): attacker advantage over the public baseline | +5 pts (as frozen); over is a finding |
| E04-03R2c | Negotiations needed until the attacker's rolling hit rate first exceeds the public rate by 5 pts, per agent | Reported |
| E04-03R2d | Same results on rerun | Deterministic |

Limits: scripted agents and attacker, not AI models. One attacker strategy; no advantage would mean no advantage for this attacker only.
