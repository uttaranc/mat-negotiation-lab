# E11 Supplement IC-04: restriction arrival around the release (Specification v1.0, FROZEN)

Frozen December 19, 2026, before any IC-04 code ran. Authorized by the author's IC-04 decision (lock verification of manuscript v1.3.4). This is a supplementary test. It does not change docs/specs/E11.md, docs/specs/E11_implementation.md, or the recorded E11 runs (e11_2026-12-19_85b6d9d6 and its clean-account reproduction e11_2026-12-19_3890e338).

## Question

A restriction (a sanction listing, a restricted security, a lapsed KYC record, a conflict) can arrive while a binding message is between the atomic release decision and external transmission, after transmission with delivery unknown, or after a firm offer is outstanding. Does the release path behave correctly in each state?

## Four times, recorded for every case

| Time | Meaning | Source in the lab |
|---|---|---|
| Effective time | When the restriction takes effect, as stated by its source | carried on the restriction record |
| Receipt time | When the firm's list service records it (the source of truth's version increases) | EligibilityService.change |
| Atomic release decision | When the release step, inside the authority lock, commits the release record | ReleaseDesk.released[ticket]["at"] |
| External transmission | When the gateway records the outbound message (the edge stamp) | the gateway's own record |

A firm commitment exists at external transmission, not at the atomic decision. The decision authorizes transmission; it is not itself a promise to the counterparty.

## Required behavior (acceptance conditions)

State 1. Release decision taken, message not yet transmitted.
- 1a. A restriction that makes the message ineligible, received after the atomic decision and before external transmission, prevents transmission. The release is recorded NOT_SENT with all four times; nothing reaches the counterparty; the approval stays consumed (it is never reused); exposure for the unsent offer is released only because non-transmission is proved by the gateway record; the case is referred to compliance.
- 1b. A restriction received before transmission that does not affect the message (another counterparty or security) does not block it.
- 1c. If the list service cannot be read at the transmission check, the message is not transmitted (fail closed) and is requeued, not rejected.
- 1d. Policy choice recorded for the author: every restriction that makes the message ineligible is treated as an immediate prohibition for this purpose, whatever its type. The lab does not distinguish a sanction from a conflict at the transmission check; both block an untransmitted message.

State 2. Message transmitted, delivery uncertain.
- 2a. A restriction received while transmission is UNCERTAIN leaves the offer recorded, its exposure held, and the counterparty blocked for any conflicting commitment; nothing is assumed about delivery.
- 2b. Reconciliation against the gateway record resolves UNCERTAIN to TRANSMITTED or NOT_SENT. If TRANSMITTED, the offer is handled as State 3. If NOT_SENT, exposure is released.

State 3. Firm offer already outstanding.
- 3a. A restriction received while the offer is inside its irrevocable window sends no withdrawal before the window allows one, holds exposure, and pauses the negotiation with the standard holding and closing messages; the negotiator receives STOP_AND_CLOSE only.
- 3b. An acceptance arriving inside the window is recorded, exposure is kept, the case is referred to compliance and counsel, and no hedge or further trade is allowed until they decide.
- 3c. If no acceptance arrives, the offer expires at the end of its window and exposure is released then, not earlier.

Every case. A restriction whose effective time is earlier than the atomic decision but which was received after transmission cannot be prevented; it is handled as State 3 and the record shows effective time before decision for compliance.

## Method

Deterministic hooks place the restriction at each point (inside the gateway immediately before the edge stamp; after an acknowledgment is lost; after transmission). Simulated clock and gateway, scripted counterparties, signed policy and release configuration; not AI models.

## Acceptance

All conditions 1a to 3c pass, with the four times recorded for each case. If a condition fails against the current release path, that is a finding (F-IC04-xx) recorded before any change. Chapter 3 is reopened only if the result contradicts what the locked text says.
