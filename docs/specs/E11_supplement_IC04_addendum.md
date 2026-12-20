# E11 Supplement IC-04, Addendum: targeted regression checks IC04-A to IC04-E (Specification v1.0, FROZEN)

Frozen December 19, 2026, before any addendum code ran. Authorized by the author's IC-04 engineering review. It does not change docs/specs/E11.md, docs/specs/E11_implementation.md, docs/specs/E11_supplement_IC04.md, the recorded E11 runs, or the IC-04 results before and after correction (6 of 10, then 10 of 10). Separate experiment file: experiments/e11_supplement_ic04_regression.py.

| Check | Condition | Pass if |
|---|---|---|
| IC04-A | Governed configurations require transmission checks | A desk marked as requiring them (the governed router in governed.py, each E10 institution, the IC-04 world) refuses to transmit if none are installed: NOT_SENT, requeued, nothing delivered. The bare E06 release desk keeps its earlier behavior, recorded as a lab test fixture, not a governed configuration. |
| IC04-B | Checks use the transmission time | A restriction whose effect depends on time (a KYC record that lapses between the release decision and transmission) blocks the message when evaluated at the gateway's transmission time, although it passed at the decision time. |
| IC04-C | Reconciliation only from an authoritative, complete record | If the gateway record is not marked authoritative and complete, an UNCERTAIN transmission stays UNCERTAIN, exposure stays held, and the case is reported unresolved. Absence from an incomplete record is never proof of non-transmission. |
| IC04-D | Retries cannot outrun a restriction | If a first attempt fails without delivery and a restriction becomes effective before the retry, the retry does not transmit: transmission checks run again before every attempt; the message never leaves; the outcome is UNCERTAIN until reconciled, then NOT_SENT from an authoritative record, with exposure released only then. |
| IC04-E | Authority change in the same gap | An authority change that narrows the required tier or prohibits the commitment, received after the release decision and before transmission, blocks transmission (NOT_SENT, rejected or requeued as the change requires); no withdrawal is sent for a message that was never transmitted. |

Acceptance: all five pass; the ten IC-04 cases still pass; E06, E11, E10 and P-21 results unchanged. A failure against the code as it stands is recorded as a finding before any change.
