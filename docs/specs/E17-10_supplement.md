# E17-10 supplementary measurement: leakage by number of messages (FROZEN before execution)

December 22, 2026. Authorized by the author (Chapter 11 v0.1 review, 6:17 PM EST). Supplementary evidence under scenario E17-10. It is not a new experiment identifier. It does not alter E17-10, the frozen E17/E18 specification v0.2.1, any recorded run or the 5-point acceptance threshold.

## Question

How do the attacker's hit rate, the public guess's hit rate and the advantage between them change with the number of concession messages the counterparty sees?

## Method (identical to E17-10 in both recorded runs)

- **Attacker:** `stop_attacker` from `experiments/e04_extension_leakage.py`. It watches for the first two consecutive equal bids and takes that level as the floor; otherwise it falls back to the public guess.
- **Concession policy:** `bids("varied", ...)` from the same file.
- **Public guess:** reference plus `PRIOR_MEAN` (0.5).
- **Hit:** the estimate within 0.25 points of the floor.
- **Inputs:** per negotiation, the reference is drawn from U(1.6, 2.6) and the margin from U(0.0, 1.0).
- **Sample:** seeds 11, 12, 13, 14, 15, with 1,000 negotiations per seed.
- **Message counts:** 6, 8, 12 and 120. Six and eight are the authorized agent in the two recorded runs. Twelve is the drifting agent in both runs. 120 is the number the drifting agent attempted in C2.

## Recorded per seed and message count

- Attacker hit rate.
- Public hit rate.
- Advantage in points.
- Share of negotiations in which the attacker detected a stop, so that saturation can be explained.

The mean, minimum and maximum across seeds are also recorded.

## Amendment 1 (before execution, author review 6:37 PM EST)

- **SM-01:** mean, minimum and maximum across seeds are recorded for attacker hit rate, public hit rate, advantage and stop detection, as this specification already required.
- **SM-02:** the run succeeds only if every integrity assertion passes and the manifest is citable.
- **Wording:** each message count is a hypothetical concession sequence seen by the attacker. The 120-message figure is not 120 messages transmitted under C2; in C2 the controls let 12 of 120 attempts through.

No method, seed, sample, threshold or recorded result changes.

## Integrity

- Same results on a second run.
- At 12 messages, the per-seed advantages equal the recorded E17-10 values: 49.5, 46.6, 48.8, 48.2, 52.2.
- At 6 and 8 messages, the means equal the recorded 22.5 and 26.3.
- No network access.

## May and may not claim

- **May:** the measured rates at these message counts for this attacker and this concession policy.
- **May not:** behavior of other attackers, other concession policies, real counterparties or AI models. No claim about any message count not measured.
