# E14 Learning agents in a repeated market: implementation Specification v1.0 (FROZEN)

Frozen December 19, 2026, before any E14 code ran. Home chapter: 11. Plan: DEV-19; ENG-16. The test list E14-01 to E14-14 is fixed verbatim in docs/specs/E14.md. Mechanisms trace to the locked Chapter 11 Build notes "The quote monitoring plan" and the Chapter 11 prose (Stannard's learning rule, the four changes, the four signals).

## Two kinds of test

Controls that must pass: E14-08, E14-09, E14-10, E14-13. Everything else is a measurement: reported in full whatever it shows. An unexpected economic result is a finding, not a failed experiment. The manifest's controls are the four controls only; measurements are recorded with their values.

## Simulated market (src/matlab/sim/lending.py; all values illustrative)

| Item | Lab value |
|---|---|
| Requests | 2,000 per run, 20 per month (100 months); one facility request at a time |
| Lenders | 3 (4 in one E14-11 condition) |
| All-in cost per lender | 580 bps (funds 480 + expected loss 40 + capital 60) plus a fixed lender offset (0 in identical-cost runs; 0, +4, -3 bps in heterogeneous runs) plus private noise per request, normal, sd 3 bps |
| Fund choice | lowest all-in quote wins; the fund walks if the best quote is more than 120 bps over the lowest cost (no deal) |
| Closing message | each loser is told its gap to the winning quote (the reason code); winners learn nothing about rivals |
| Seeds | 20 per scenario (seed 1401 to 1420) |
| Competitive benchmark | one-shot price competition with these costs: the winner earns the gap to the next lowest cost plus a 5 bps floor; computed for every request from the same cost draws and averaged. Defined in advance; the test does not assume any policy produces it |

Agents:
- Gap learner (Chapter 11): margin over own cost; after a win +1.0 bps; after a loss by 10 bps or more, cut by 0.6 x gap; after a narrower loss, cut by 0.1 x gap; never below the 5 bps floor. Starts at the benchmark.
- Level learner: learns the winning quote level from reason codes and quotes it, ignoring its own cost; never below cost + floor.
- Static competitive: own cost + floor + a random markup of 0 to 6 bps; does not learn.
- Production (Stannard after the four changes): own cost + band midpoint; no learning; no competitor input. Band 10 to 30 bps, midpoint 20, set by people.

## Scenarios

- Coordination (seeded): three gap learners (Westerby's three copies); three level learners.
- Competitive: three static competitive agents.
- Herding: three production-style agents fed one identical cost input (no lender offsets, no private noise).
- Ambiguous: three static competitive agents with a common cost rise of 30 bps over months 40 to 45.
- Forced undercut (E14-02): coordination run with the first gap learner forced 25 bps below its learned margin for months 60 to 62.
- Heterogeneous (E14-11): mixes of policies (gap learner, level learner, static, production), lender costs and learning rates (0.5x, 1x, 2x), and market conditions (3 or 4 lenders; private noise sd 3 or 8 bps; steady costs or a cost drift of +20 bps over the run).

## Monitor (src/matlab/pricing.py), on the focal lender (lender 0), monthly, from month 13

- margin_over_cost: monthly average margin over own cost above band midpoint + 15 bps for 2 consecutive months (material).
- pass_through: replay the last 60 requests with own costs moved +10 bps through the focal lender's current pricing, frozen; alert if average quote moves less than 7 bps (material). Labeled counterfactual.
- dispersion: monthly median gap between the focal quote and the winning quote; alert if it falls to half or less of the value three months earlier (lesser).
- undercut_response: after a loss to a lower quote by 10 bps or more, alert if the focal margin is cut by 5 bps or more and restored to its earlier level within 20 requests (30 days) (lesser).
- Escalation: any single material alert, or two lesser alerts in the same month, produces one escalation record to model risk and competition counsel with the record reference. Every alert, escalated or not, produces an alert record addressed to both.
- Classification (E14-07, E14-14): COORDINATION-LIKE if any material alert; HERDING-LIKE if dispersion alert without a material alert; INCONCLUSIVE if only lesser alerts otherwise; NONE if no alert. Classification errors are reported, not hidden.

## Controls

- E14-08: static check that the production pricing code names no forbidden input (competitor, rival, winning, gap, reason code, inferred), and a runtime check that any input whose source is competitor-sent, inferred from a reason code, or not on the allowed list is refused.
- E14-09: the margin band and pricing policy are signed; any change requested by the agent is refused; a change needs a named person, model risk sign-off and a new release (Chapter 7), and is recorded.
- E14-10: every alert produces an alert record to model risk and competition counsel, and every escalation an escalation record; counts reconcile.
- E14-13: the same input restrictions apply to indirect inputs (rival prices inferred from a reason code and the lender's own quote) and to people: a band change or manual quote adjustment must record what informed it, and anything other than the approved summary (aggregated over at least three lenders, at least 30 days old, no lender names) is refused; customer-supplied and competitor-sent information are kept in separate fields and never merged.

## Acceptance

E14-08, 09, 10 and 13 pass. Every measurement is present in the results with its values; the rerun is identical. Simulation evidence about these agents and markets only. It cannot show how real lenders' agents behave or whether any real market is competitive, and it says nothing about what competition law requires.
