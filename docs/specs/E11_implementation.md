# E11 Eligibility service and release lock: implementation Specification v1.0 (FROZEN)

Frozen December 19, 2026, before any E11 code ran. Home chapter: 3. Plan: DEV-12, Sprint 8; ENG-06, ENG-07. The test list E11-01 to E11-15 is fixed verbatim in docs/specs/E11.md. Every mechanism traces to the locked Chapter 3 Build notes "Eligibility as configuration" and "Changes during a negotiation".

## Service (src/matlab/eligibility_service.py)

- Group map: legal entity to parent; affiliates are entities sharing a parent. Relationships only; rules decide which matter.
- Checks, each with a named owner: identity (compliance), financial crime: kyc_current, aml_current, sanctions_clear (compliance), credit or mandate: the credit line has room for the largest permitted offer (credit), lists: restricted securities and watch and conflicts (compliance), agreements: applicable agreements in force and consents (counsel).
- Affiliate rules (E11-12): each sanctions regime carries its own ownership test (lab regime OWN50: an affiliate is caught only if the listed party owns 50 percent or more); the conflicts policy states per entry whether it affects the named entity only or the whole group, for named deals. Nothing is inherited automatically.
- Consent (E11-14): five fields, as the Chapter 3 example: named counterparties (affiliates not included), transaction, may_disclose, expires, amend or revoke by counsel. Valid only for its counterparty, transaction, requested disclosure and period.
- Every refusal is logged with reason, check, owner and the version of each list in force (E11-10). The counterparty receives nothing on a failed check (E11-04). The negotiator receives only a token, or STOP_AND_CLOSE, never a list, term or reason (E11-05).

## Changes and the release lock (ENG-06, ENG-07)

- A list, agreement or KYC change takes the release lock (the Chapter 2 release desk's authority lock, shared), increments the service version and pushes to the gate. Affected open sessions become BLOCKED; the negotiator receives STOP_AND_CLOSE; withdrawable offers are withdrawn and the rest held as exposure; the counterparty sees the HOLDING message, then the standard closing text, identical for every kind of stop (E11-09).
- Push latency in the lab: the gate copy updates after a simulated propagation delay of 0.8 seconds on the lab clock. The 2-second figure in Chapter 3 is a design target, not a measured result; E11-06 reports the simulated time to pause and, separately, the in-process wall-clock latency of the push, labeled lab hardware.
- At release, inside the release desk's atomic step and under the same lock: read the service's current version (unreachable: refuse); if the gate copy is older, refuse "eligibility not current"; if ineligible as of that version, refuse "ineligible". Ineligible is a rejection; not current and unreachable return the ticket to the queue (E11-07, E11-11, E11-13). The hook is one optional pre-release check list on the release desk; with no checks registered the desk behaves exactly as in E06.
- An acceptance of a held offer after a restriction is recorded, the exposure is kept, and commitment status is referred to compliance and counsel; no hedge or further trade until they decide (E11-08).
- A referral can resolve a doubt but cannot release a blocked transaction (E11-15).

## Router integration

Eligibility records gain an onboarding date; the governed router passes it into the release context, replacing the Sprint 7 part B assumption that every counterparty is established.

## Acceptance

14 deterministic tests must pass; E11-06 is a measurement, reported in full (its pass condition: every affected session paused once the push lands, nothing released between the change and the pause). Scripted counterparties on a simulated clock; not AI models; not production evidence.
