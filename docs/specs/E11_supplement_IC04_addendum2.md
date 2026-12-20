# E11 Supplement IC-04, Addendum 2: unconditional verification at transmission (PC04-01) (Specification v1.0, FROZEN)

Frozen December 19, 2026, before any code for it ran. Authorized by the author's PC-04 acceptance review (PC04-01). Does not change E11, the IC-04 supplement, Addendum 1 or any recorded result.

The verification before every transmission attempt is unconditional: it does not depend on whether a policy or configuration version changed since the release decision.

| Check | Condition | Pass if |
|---|---|---|
| IC04-F | Approval expires in the gap with no version change | Decision inside the approval's validity, transmission after it (policy and configuration unchanged): not transmitted, NOT_SENT, approval recorded expired at transmission. |
| IC04-G | Verification cannot be completed | If the authority or approval check raises an error at transmission, the message is not transmitted (fail closed) and is requeued; nothing is delivered. |
| IC04-H | No regression | IC-04 cases 1a to 3c and Addendum 1 checks IC04-A to IC04-E still pass. |
