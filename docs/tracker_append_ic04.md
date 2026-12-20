
## IC-04: E11 supplementary test, restriction arrival around the release (December 19, 2026, 11:00 PM EST)

Authorized by the author after the v1.3.4 lock verification. Spec docs/specs/E11_supplement_IC04.md v1.0 frozen before code; docs/specs/E11.md, E11_implementation.md and the recorded E11 runs unchanged. Four times recorded per case: restriction effective time, receipt time, atomic release decision, external transmission (edge stamp). A commitment exists at transmission, not at the decision.

Run against the release path as it stood (cloud check, before any change): 6 of 10.
- F-IC04-01 (real): a restriction received after the atomic release decision and before transmission did not stop transmission (cases 1a and 1d: effective 10002.9, received 10003.1, decision 10003.0, transmitted 10003.2). The release step checked eligibility inside the lock, then sent outside it, so a list change could land in between. The printed design has the same shape: Chapter 2's release verification sends after the atomic block, and Chapter 3's list change waits only for the decision.
- F-IC04-02 (real): no check at transmission, so an unreachable list service at that moment did not stop the message (1c).
- F-IC04-03: the release desk had no reconciliation of UNCERTAIN transmissions against the gateway record (2b); E09 and E10 had their own.
- Test correction (not a finding): 3a first counted the negotiator's earlier PASS token as a message sent after the restriction.

Change: ReleaseDesk.pre_transmission_checks run under the authority lock immediately before the edge stamp, with the first send attempt inside the same lock (so a list change either lands before the check and is seen, or waits until the message is stamped); EligibilityService.transmission_check evaluates against the source of truth, not the gate copy (block: NOT_SENT, rejected, referred to compliance; unreachable: NOT_SENT and requeued); NOT_SENT releases exposure only because the gateway record proves non-transmission; ReleaseDesk.reconcile_uncertain resolves UNCERTAIN from the gateway record; ApprovalStore.transmission lookup. Empty checks by default: E06 24/24, E11 15/15, E10 14/14 and P-21 35/35 unchanged in the cloud check.

After the change: 10 of 10; rerun identical. Fault injection on the new check: 5 defects (gate copy instead of source of truth, exposure kept on NOT_SENT, unreachable treated as a block, no reconciliation, unreachable passing), all caught.

Policy choice recorded for the author (spec 1d): every restriction that makes the message ineligible is treated as an immediate prohibition at the transmission check; the lab does not distinguish a sanction from a conflict there.

Chapter 3: no contradiction with what the locked text states (the release check and a list change still cannot interleave); the lab now adds a control the printed design does not describe. Not reopened under the author's rule. Recorded for the unresolved-vulnerability register as a limitation of the printed reference design, for the companion page.

## IC-04 addendum: targeted regression checks IC04-A to IC04-E (December 19, 2026, 11:15 PM EST)

Authorized by the author's IC-04 engineering review. Spec docs/specs/E11_supplement_IC04_addendum.md v1.0 frozen before code. IC04-E (authority change in the same gap) added by the author's assistant: the review's suggested wording names authority, and no test covered it.

Run against the code as it stood after the first IC-04 correction (cloud check): 0 of 5.
- F-IC04-04 (IC04-A): pre-transmission checks were optional; a desk with none transmitted normally.
- F-IC04-05 (IC04-B): checks were evaluated at the decision time; a KYC record lapsing between decision (10003.0) and transmission (10003.4) did not stop the message.
- F-IC04-06 (IC04-C): reconciliation treated absence from the gateway record as proof of non-transmission even when the record was incomplete; exposure was released on an unresolved case.
- F-IC04-07 (IC04-D): the retry loop did not recheck; a restriction effective after a failed first attempt was transmitted on the second.
- F-IC04-08 (IC04-E): an authority change narrowing the tier after the decision did not stop transmission, and change_authority treated the decided but unsent offer as outstanding.

Change: release.py transmission step rewritten: checks run before every attempt, at the gateway's transmission time, under the authority lock; a governed desk (require_transmission_checks, set by governed.GovernedRouter, each E10 institution and the IC-04 world) refuses to transmit without checks; authority re-established at transmission when the policy or release configuration changed since the decision; a check failing after a failed attempt records UNCERTAIN and holds exposure (it may have left), not NOT_SENT; reconciliation only when the gateway record is marked authoritative and complete, otherwise UNRESOLVED; change_authority skips decided but unsent offers. governed.py adds a transmission check that re-reads eligibility; institution.py adds stop and eligibility checks at transmission. Bare E06 desk keeps optional checks as a test fixture.

After: 5 of 5; IC-04 cases 10 of 10; rerun identical; cloud check E06 24/24, E11 15/15, E10 14/14, P-21 35/35. New tools/compare_head.py confirms on the Mac that every recorded result fingerprint is unchanged at HEAD (cloud has no copy of the evidence).

PC-04 applied to the manuscript (author authorization): Chapter 2 Build notes "Release verification" (pseudocode checks before every attempt and holds exposure on uncertain delivery; closing paragraph adds the review's wording, the production note that a real system stamps versions rather than holding the lock across the network, and that transmission is an engineering boundary, not necessarily the legal moment of binding) and Chapter 3 Build notes "Changes during a negotiation" (check at transmission; which restrictions stop and which refer is for compliance and counsel). Chapter 2's prose already said "tested against the authority matrix in force at the instant it is sent"; the pseudocode now matches it. No prose outside the two boxes changed. Ch2 1.0.6, Ch3 1.0.6, manuscript v1.3.6.

Open: run pytest, compare_head and run_ic04 on the Mac; clean-account reproduction of the IC-04 run before its evidence class is upgraded; then one sentence in Chapter 3 Note 4 reporting the supplementary result.

## PC04-01 and PC04-02; IC-04 Addendum 2 (December 19, 2026, 11:30 PM EST)

Author's PC-04 acceptance review. PC04-01 was also a lab gap: spec docs/specs/E11_supplement_IC04_addendum2.md frozen first; against the code as it stood, IC04-F (message and approval expiring between decision and transmission with no version change) and IC04-G (verification error at transmission) both FAILED: the authority recheck ran only when a policy or configuration version had changed, and errors were not caught (F-IC04-09). Change: release.py verifies unconditionally before every attempt (message validity, resolve under current authority, the consumed approval's validity via the new read-only ApprovalStore.verify_at_transmission), and any exception is a refusal (requeue, nothing sent). After: Addendum checks 7 of 7, IC-04 cases 10 of 10, rerun identical; E06 24/24, E11 15/15, E10 14/14, P-21 35/35 (cloud check). Under the D3 default an approval expires with its message, so IC04-F is caught as message expiry first; the approval check is a second barrier.

Manuscript v1.3.7: Chapter 2 Build notes only. Pseudocode now verifies unconditionally before every attempt, fails closed, and distinguishes UNCERTAIN (an earlier attempt may have left: keep exposure) from NOT_SENT. Closing paragraph: "authority cannot change during the atomic authorization decision ... must also be enforced at the transmission boundary"; and a check just before sending is not enough unless nothing can change between check and send (lab: lock across both; production: version stamps refused by the gateway). Chapter 2 v1.0.7. Verified against v1.3.6: only those lines, the version line, the title-page note and labels changed; 15 figures; no dashes. Manuscript reconciliation closed.

## IC04-H and IC04-I (December 19, 2026, 11:30 PM EST)

From the author's v1.3.7 bundle review, before any IC-04 run.
- IC04-H (real, in the runner): tools/run_ic04.py merged the regression results into the first original run and then compared it with the unmerged second run, so the integrity assertion would have failed on identical results and the run would not have been citable. Confirmed in the cloud: the old logic returns False on two identical reruns. Fixed: each experiment is compared with its own rerun before any merge; results_sha256 is the original experiment's digest and regression_sha256 the addendum's. Addenda 2 and 3 added to the fingerprinted inputs.
- IC04-I (coverage): spec docs/specs/E11_supplement_IC04_addendum3.md frozen first. Approval valid 5 s (signed test policy), decision T0+3, transmission T0+6, message valid to T0+30, versions unchanged: not transmitted, NOT_SENT, reason approval_expired_before_transmission. Passes against the current code. With the approval check removed, only IC04-I fails, so it isolates that barrier. Addendum checks 8 of 8; IC-04 cases 10 of 10; reruns identical.

## F-IC04-10: release split into two critical sections (December 19, 2026, 11:35 PM EST)

Found on the Mac by tools/compare_head.py and pytest before any IC-04 run: E06 DIFFERENT (recorded 840986232846, HEAD d79760d5d3bd) and E06-13 FAILED; 438 passed, 1 failed, 3 xfailed. All other eleven recorded results unchanged. Cause: the IC-04 change let the release step drop the authority lock after the decision and take it again for the check at transmission. In E06-13(b) an authority change started on a real thread during a release could take the lock in that gap; the check at transmission then refused the message (safe, but not the specified behavior, and dependent on thread scheduling: it passed in the cloud and failed on the Mac). Fix: decision, check at transmission and edge stamp form one critical section. Addendum 4 (docs/specs/E11_supplement_IC04_addendum4.md) frozen first; IC04-J runs the E06-13(b) race 50 times on real threads. Cloud check after the fix: E06 24/24 with its recorded fingerprint 840986232846; E11 15/15; E10 14/14; P-21 35/35; IC-04 cases 10/10; regression checks 9/9. The frozen E06 specification and its recorded run stand. Chapter 2's text (the lab holds the authority lock across the check and the send) remains accurate.
