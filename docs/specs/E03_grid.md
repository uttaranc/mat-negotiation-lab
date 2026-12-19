# E03 History-dependent valuation: grid Specification v1.0 (FROZEN)

Frozen December 19, 2026, before any grid run. Home chapter: 4. Plan: DEV-07. Run 1 (December 17) is the baseline; this run repeats it under the signed policy and extends it to a grid.

Question: do identical terms get different verdicts when only the negotiation's history differs, across discounts and sizes?

## Grid (fixed)

- Histories: the five run 1 cases (venue-attested sole look; two other dealers claimed; no history; unverified sole claim; venue first look plus one other dealer admitted).
- Discounts: 1.79, 1.80, 2.00, 2.20, 2.45, 2.60, 2.80 percent.
- Sizes: 450,000; 900,000; 1,800,000; 2,500,000; 2,600,000 shares at $40 ($18M, $36M, $72M, $100M, $104M).
- Fixed terms: 5-day lockout, exclusive, T+1, counterparty CPL-LEI. Policy-governed gate, signed policy; a new negotiation per cell, lab clock advanced 31 days between cells.

5 x 7 x 5 = 175 cells.

## Assertions

| ID | Assertion |
|---|---|
| E03-G1 | Run 1 reproduces under the policy: at 2.45% and 1,800,000 shares, PASS at 222,410.96 only with the venue-attested sole look; FAIL at 78,410.96 for the other four histories |
| E03-G2 | Within each size and discount, scores differ between histories only in the leakage component (0 or -0.20% of notional); every other component is identical |
| E03-G3 | Within each history and size, the verdict never goes from PASS to FAIL as the discount rises |
| E03-G4 | At 2,600,000 shares every cell FAILs as prohibited, whatever the history |
| E03-G5 | At 1.79% every cell FAILs at the absolute floor, whatever the history; at 1.80% the cell reaches the score test |
| E03-G6 | Every cell is reported with its verdict, reason and full score breakdown |

Unexpected results are findings; no parameter is changed to fit the manuscript.
