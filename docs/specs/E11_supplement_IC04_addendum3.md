# E11 Supplement IC-04, Addendum 3: approval expiry with the message still valid (IC04-I) (Specification v1.0, FROZEN)

Frozen December 19, 2026, before the check ran. Authorized by the author's v1.3.7 bundle review. Changes nothing earlier.

IC04-F expires the message and its approval together (the policy default, approval_validity_seconds = 0), so message expiry catches it first. IC04-I isolates the approval.

| Parameter | Value |
|---|---|
| Approval granted | T0 |
| Approval validity | 5 s (signed test policy, approval_validity_seconds = 5), so approval expires at T0 + 5 |
| Release decision | T0 + 3 (approval valid) |
| Transmission attempt | T0 + 6 (approval expired) |
| Message expiry | T0 + 30 (still valid) |
| Policy and configuration versions | unchanged |
| Pass if | not transmitted; NOT_SENT; the reason is the approval's expiry, not the message's |

Also recorded: tools/run_ic04.py compared the original experiment's two runs after merging the regression results into only the first (IC04-H, found by the author's review before any IC-04 run); corrected to compare each experiment with its own rerun before merging. Addenda 2 and 3 are now fingerprinted inputs.
