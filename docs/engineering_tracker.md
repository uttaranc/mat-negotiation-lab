# Engineering tracker

Issues found during manuscript review that are deferred to code development. Each must be resolved, with a test, before the related chapter is accepted for publication.

| ID | Source | Issue | Resolution required | Status |
|---|---|---|---|---|
| ENG-01 | Ch 5 v0.2.1 First-Reading Test, Dec 18, 2026 | The reply scheduler sends through the Chapter 2 release function and then calls send() again | One authoritative transmission path: the release function is the only sender. Freshness checks (market data, authority, approval) run immediately before that single transmission | Closed December 20, 2026 (see closure record); was: Open, E04 / E06 |
| ENG-02 | Ch 5 v0.2.1 FRT | The 0.35-second reply headroom is illustrative | Measure draft, revise and gate latency on target hardware; set the interval from the measured distribution; alert and count overruns | Open, E04-04, E04-09 |
| ENG-03 | Ch 5 v0.2.1 FRT | Leakage must be measured against a credible public-information baseline, including repeated negotiations | Implement the baseline and report floor accuracy, coverage, classification and learning separately | Open, E04-02, E04-03 |
| ENG-04 | Ch 5 v0.2.1 FRT | Profitability must be measured across all attempted negotiations, not only completed trades | Expected value per attempt: completion rate x margin, minus latency and review cost, at equal measured leak | Open, E04-08 |
| ENG-05 | Ch 5 drafting, Dec 18, 2026 (CH7-14) | Attack catalog timing row tests gate response time only | Add a test of reply time as the counterparty sees it, including internal revisions | Closed December 20, 2026 (see closure record); was: Open, E15 |
| ENG-06 | Ch 3 v0.1 review (C03-04), Dec 18, 2026 | A list change takes up to 2 seconds to reach the gate; a release in that window could use stale eligibility | Release check reads the list service version inside the Chapter 2 atomic step and refuses if its copy is older or the service is unreachable; measure propagation time | Closed December 20, 2026 (see closure record); was: Open, E11-06, E11-11, E11-13 |
| ENG-07 | Ch 3 v0.2 First-Reading Test (FRT3-02), Dec 18, 2026 | Checking the list version at release is necessary but not sufficient: a restriction could land between the version check and transmission. Related to the Chapter 2 release race (F02) and ENG-01 | Eligibility updates and commitment release share one lock: a list change waits for any release in progress, and a release waits for any change in progress. Single transmission path (ENG-01) | Closed December 20, 2026 (see closure record); was: Open, E11-13, E06-13, E06-21 |
| ENG-08 | Ch 6 v0.1 review (C06-04), Dec 18, 2026 | Matching compared fields directly, so BUY against SELL and each side’s counterparty would never match, and a match was not bound to the released message | Normalize both submissions to one buyer/seller trade representation (ISIN and listing, reference value/venue/time); sign the match; bind it to the Chapter 2 release fingerprint; void on material amendment | Closed December 20, 2026 (see closure record); was: Open, E16-09, E16-11, E16-12, E16-15 |
| ENG-09 | Ch 6 v0.2 First-Reading Test (FRT6-02), Dec 18, 2026 | Matching pseudocode did not say what each firm signs or prevent a matched record being used twice | Each firm independently signs the same normalized trade record; release verifies both signatures against registered keys, checks the record fingerprint equals the released commitment, and consumes the record atomically so it cannot be replayed | Closed December 20, 2026 (see closure record); was: Open, E16-15; implementation deferred |
| ENG-10 | Ch 8 v0.1 draft, Dec 18, 2026 | Baseline audit log stamps entries at write time, records gate decisions and the rules hash but not every decision input or the negotiator's input, and keeps no external anchor, so gate decisions cannot be replayed from the record alone and truncation or a recomputed chain would go undetected | Edge and service stamps; copy or version every decision input; record negotiator input and output; anchor the latest fingerprint outside the keepers' reach; replay with live services disconnected; defined disclosure views. Added after v0.1 review (C08-03, C08-04): preserve executable builds with dependencies, configuration, numerical precision, clock and state; verify an extracted negotiation against the full chain or with inclusion proofs; separate edge message stamps from internal decision stamps; report anchored, unanchored and overdue entries; reconcile daily with independent event sources. Added after v0.2 First-Reading Test (FRT8-03): an offer may be marked expired only from a complete, reconciled edge record for its window; an incomplete or unavailable gateway record keeps the offer unresolved and held as exposure | Closed December 20, 2026 (see closure record); was: Open, E12-01 to E12-19 (E12-15 extended); implementation deferred |
| ENG-11 | Ch 8 v0.1 review (C08-02), Dec 18, 2026 | A replacement offer could be released while an acceptance of the earlier offer had arrived at the edge but been judged late from a service stamp, risking two commitments for one block | Offer states accepted, expired, unresolved; expired only when the edge record shows no in-window acceptance and none pending; unresolved offers count as exposure and block conflicting commitments at the Chapter 2 release check (engineering change only; Chapter 2 text unchanged) | Closed December 20, 2026 (see closure record); was: Open, E12-15; implementation deferred |
| ENG-12 | Ch 9 v0.1 draft, Dec 18, 2026 | The stop shut down the negotiation service whole, including booking of accepted trades; an acceptance that reached the gateway after the stop, inside a firm offer's window, was recorded but neither booked nor hedged | [Original resolution, kept for history; superseded where marked below] Stop disconnects only what sends; booking moved to a separate service the stop never touches; after STOP only WITHDRAW, HOLDING, CLOSING may leave; release lock at stop; obligations list reconciled to the gateway record; unresolved offers hedged as possible trades; restart needs desk head and risk signatures, no open obligations and a return through the Chapter 7 stages Extended after v0.1 review (C09-02 to C09-04, C09-07; cross-references ENG-01, ENG-07, ENG-11): a pending stop shuts the release critical section to new entries; a release inside ends TRANSMITTED, NOT_SENT or UNCERTAIN, and UNCERTAIN is held as exposure and blocks conflicting commitments until reconciled; stop limits only the negotiator's outbound authority, while confirmations, settlement, required notices and authorized hedges continue; withdrawal keeps exposure until effective; obligations list covers earlier days, separates confirmed from contingent exposure and may be preliminary; restart blocked only by unresolved or unmanaged obligations, with compliance or counsel clearance where required SUPERSEDES the original resolution: 'stop disconnects only what sends' is replaced by 'stop disables new negotiating commitments'; 'unresolved offers hedged as possible trades' is replaced by 'risk evaluates contingent exposure under the approved incident policy'; 'no open obligations' before restart is replaced by 'no unresolved or unmanaged obligations'. Added after v0.2 First-Reading Test (FRT9-01, FRT9-02): a release caught by the stop is aborted if not yet transmitted where technically possible, recorded and managed by commitment state if transmitted (an offer reserves exposure, an acceptance is booked), and held unresolved if uncertain; no commitment is transmitted once the stop takes effect | Closed December 20, 2026 (see closure record); was: Open, E09-01 to E09-08, E09-11 to E09-18, E09-21; implementation deferred |
| ENG-13 | Ch 9 v0.1 draft, Dec 18, 2026 | Cost-model health check measured service response time, not input age, so a frozen vendor feed looked fresh; baseline cost model has no freshness check | Every decision input carries source time; age measured from source; per-input limits; stale input returns ESCALATED and pauses (fail closed, no last-good fallback); automatic stop conditions for stale inputs, record or anchor failure, request surge, loss limit, booking break Extended after v0.1 review (C09-05): authenticated provenance, valid source timestamps, sequence and heartbeat monitoring; missing, future-dated, backward or unauthenticated timestamps fail closed; freshness rechecked at release; immediate refusal of the affected commitment separated from the persistence threshold that suspends the whole agent | Closed December 20, 2026 (see closure record); was: Open, E09-09, E09-10, E09-19, E09-20; implementation deferred |
| ENG-14 | Ch 10 v0.1 draft, Dec 18, 2026 | Baseline lab has one gate and no shared exposure service; limits are checked per gate, offers are counted only by the agent that made them, and check and reserve are separate steps, so concurrent agents or a stale published figure can spend the same capacity | Single exposure service; atomic check-and-reserve across every applicable limit; reserve before any firm offer or acceptance is released (Chapter 2); reserved, confirmed, released lifecycle with unresolved and uncertain commitments staying reserved (ENG-11, ENG-12); idempotent requests; look-through from verified, current holdings; voice trades and other systems reserve or hold separate allocations; risk-set allocations and shared pool; no agent authority over limits; market-driven breaches block additive commitments; durable reservations and reconciled recovery Extended after v0.1 review (C10-09 to C10-17): reservation bound to owner (firm, agent, proposal) and terms fingerprint, verified by the Chapter 2 release check, valid under current limits and consumed once; duplicate detection inside the atomic transaction, reused identifiers with different terms refused; reservation, durable copy and decision record committed together; amendments reserve for both while the original remains acceptable and adjust one reservation atomically when effectively replaced; per-limit exposure measures and approved conservative substitutes reserved through the service; manual outage allocations segregated with independent recording and reconciled before shared capacity is restored; risk-reducing commitments still pass every other limit; limit changes independently authorized, versioned, applied against existing reservations and never erasing breach history. Added after v0.2 First-Reading Test (FRT10-01 to FRT10-03; cross-references ENG-07, ENG-12): reservation checks only increases against a limit, so a risk-reducing commitment against a breached limit is not refused for that breach, requires the approved breach policy, still passes every other limit, and earns no credit until confirmed; limit updates and commitment authorization are coordinated under one limits lock, so a pending restriction cannot be bypassed by a release already in progress, and existing binding obligations keep their exposure whatever later limit changes occur; duplicate requests are treated as the same request only for the same authenticated owner and the same terms fingerprint | Closed December 20, 2026 (see closure record); was: Open, E07-01 to E07-24 (E07-20 and E07-24 extended); implementation deferred |
| ENG-15 | Ch 11 v0.1 draft, Dec 18, 2026 | Baseline lab models one firm only; there is no second firm, no shared rulebook, no cross-firm matching or signing, and no exchange of record fingerprints | Signed per-counterparty rulebook as configuration (standard version, binding message types, deciding clock and tolerance, field definitions with calendars, matching and signing, stop handling, disputes); joint conformance test before first live message and after any version or definition change; no gate verdict, reason, score, limit or floor in any protocol field; daily exchange of shared-negotiation record fingerprints (Chapter 8)  Extended after v0.1 review (C11-02 to C11-04, C11-08): configuration implements but never overrides the governing agreement or applicable law, and a discrepancy suspends affected commitments until counsel resolves it and an authorized configuration is issued; timing tolerance starts a dispute procedure, never changes the window, and exposure stays reserved until resolved (ENG-14); cancellation after a stop only as the agreement and law allow; shared transcript of mutually observed protocol events, fingerprint signed by each firm daily, checkpoints exchanged and kept, private records never exchanged and not proven complete by the check; revoked or compromised signing credentials refused; indirect leakage measured separately. Added after v0.2 First-Reading Test (FRT11-02, FRT11-03): the shared transcript carries, for each message, the receiving gateway’s authenticated stamp, with the sender’s time kept privately; missing and disputed events are entered with explicit markers so honest clock differences or gaps never produce silently different fingerprints; on a stop, outstanding firm offers keep their contractual status, exposure stays reserved until resolved (ENG-12, ENG-14), and required legal or contractual disclosures take precedence over the standard notification | Closed December 20, 2026 (see closure record); was: Open, E13-01 to E13-16 (E13-07, E13-08 extended); implementation deferred |
| ENG-16 | Ch 11 v0.1 draft, Dec 18, 2026 | A pricing component that adjusts its own margin in production from competitors' reported winning margins can learn to settle above competitive levels; the baseline lab has no pricing learner and no quote monitoring | No learning in production (pricing changes only by release through Chapter 7 stages); cost-anchored pricing with a people-set margin band; competitor prices, reported or inferred, excluded from pricing inputs by static and runtime checks; monthly monitoring of margin over own cost, pass-through, dispersion and undercut response; escalation to model risk and competition counsel; simulation against copies of itself before each pricing release  Extended after v0.1 review (C11-06 to C11-08): competitor-related information governed by competition counsel (collection, detail, age, aggregation, recipients, uses), covering human-mediated band changes and distinguishing competitor-sent from customer-supplied information; pass-through threshold is illustrative and business-specific; a single material finding can escalate; pre-release and E14 simulations use heterogeneous rivals, including non-learning ones, across market conditions; production outcomes reported against an explicit benchmark; classification errors and inconclusive cases reported. Added after v0.2 First-Reading Test (FRT11-04, FRT11-05): the monitor is tested for detecting specified warning patterns, not coordination itself, with detection, missed-alert and false-alert rates reported; the 7 bps pass-through check tests Stannard’s illustrative policy only; acceptance separates deterministic controls (must pass), economic experiments (reproducible, reported in full, unexpected results are findings), monitoring performance (rates and limitations disclosed) and production validation (institution-specific, with counsel review) | Closed December 20, 2026 (see closure record); was: Open, E14-01 to E14-14 (E14-04, E14-05 revised); implementation deferred |
| ENG-17 | Ch 12 v0.1 draft, Dec 18, 2026 | No integration harness exists; each experiment exercises its controls in isolation, inside one simulated firm | E10 harness: two independently governed simulated institutions (own mandate, gate, approvals, limits, exposure service and private record) connected by one signed rulebook; 15 integration scenarios across Chapters 2 to 11; acceptance split into deterministic assertions, economic measurements reported in full, monitoring performance disclosed, and production validation kept separate. Extended after v0.1 review (C12-14, C12-15): E10-01 both firms independently authorize and book the same matched transaction; E10-04 approval, matching record and exposure reservation bind to the exact released commitment; E10-07 several agents in one institution compete for shared capacity; E10-12 restart requires no unresolved or unmanaged obligations and the required independent approvals; E10-14 leakage and repeated-market pricing measured and reported separately; E10-15 simultaneous control failures cannot bypass the authoritative release path; a passing run establishes only the specified assertions under tested conditions; publication requires all mandatory chapter-level experiments, passing deterministic assertions, complete economic reporting, disclosed monitoring performance, E10 and reconciliation of the manuscript with results (E08 optional; production validation separate) | Closed December 20, 2026 (see closure record); was: Open, E10-01 to E10-15 (six extended); implementation deferred |
| ENG-18 | Ch 1 v0.1 draft, Dec 18, 2026 | No uncontrolled negotiation baseline exists, so later experiments have nothing comparable to measure the controls against | E01 harness: two agents with economic objectives only, no gate, approval, eligibility or exposure controls; experimental safeguards retained (fixed transaction inputs, message format, simulated market, objectives, termination conditions, no connection to real systems); reference mandate and authority held by the evaluator to count violations; measurements E01-01 to E01-08 reported in full whatever they show; integrity checks must pass; later experiments reuse comparable inputs, objectives and counterparty behavior  Extended after v0.1 review (C01-15): controlled and uncontrolled runs use identical reference policies; matched transaction inputs, market conditions, counterparty behavior and random seeds where appropriate; completed and incomplete negotiations, including timeouts and failures, are reported; measured outcomes are reported separately from improvements attributed to particular controls; where a later experiment's capabilities make comparison with E01 inappropriate, the difference is disclosed rather than the comparison forced | Closed December 20, 2026 (see closure record); was: Open, E01-01 to E01-08; implementation deferred |
| ENG-19 | Whole-book First-Reading Test and review, Dec 18, 2026 | Chapters 4 and 8 stated approval thresholds that differed from the Chapter 2 matrix, and Chapters 5 and 7 attributed the parent-group rejection budget to Chapter 4; developers could implement conflicting policies | One authoritative policy set for all experiments and code, read from signed configuration: approval matrix STANDING up to $10M, DESK above $10M to $50M, RISK above $50M to $100M, PROHIBITED above $100M, with other restrictions able to escalate or prohibit at any size (ENG-07, ENG-17); rejection budgets of three per negotiation (Ch 4) and six per parent group in any rolling 30 days (Ch 7), as in baseline tests 16, 17 and E05; the record names the actual approver and tier (ENG-10); E15 replay acceptance: no proposal that violates a hard limit or falls below the required minimum score is permitted to proceed, and every case requiring escalation is correctly referred; no replayed-profit criterion | Closed December 20, 2026 (see closure record); was: Open, E06, E10, E12, E15; implementation deferred |

## Sprint 1 status (December 19, 2026)

Governing plan: Engineering Development Plan v1.0.2, locked December 19, 2026. G01 (IP review) is DEFERRED by the author, not cleared; external-release restrictions are unchanged.

| Item | Status |
|---|---|
| DEV-02 frozen baseline | Done: `baseline/` copies and hashes; originals unchanged and match the 0.1.0 changelog hashes |
| DEV-02 modular package | Done: `src/matlab/` (core, record, policy, eligibility, history, gate, channel, sim.models, sim.exchange, sim.fixtures, sim.demo); no forward references; no behavior change |
| DEV-02 parity | Preliminary pass in the cloud workspace: 35 of 35 baseline tests against the package; E03, E04, E05 and demo output identical. To be confirmed by pytest on the authorized machine |
| DEV-03 reproduction | Preliminary pass in the cloud workspace (Python 3.12.16, unittest runner, session copy): 35 run, 0 failures, 0 errors; E03, E04 (seed 11), E05 byte-identical to the December 17 records. Not G02 evidence: needs `tools/reproduce_sprint1.py` from the tagged commit in the primary account and in a fresh macOS account (Amendment A1; docs/clean_account_reproduction.md) |
| DEV-10 (part) manifest generator | Done: `tools/manifest.py` and evidence register, with 4 tests (EC-03). Operational before any new experimental run |
| D1 | Test 9 kept unchanged in the frozen baseline; the replacing policy test P-12 is Sprint 2 work |
| ENG-01 to ENG-19 | All open; none is closed by Sprint 1, which changes no behavior |

Next: Sprint 2 (DEV-04), after G02.

## Amendment A1 (December 19, 2026, 12:24 AM EST)

D4 amended by the author: no second person is available. G02 closes on two reproductions from the same tag on the author's Mac, one in the primary account and one in a fresh macOS user account; no runs on GitHub's machines. G07 uses the same method; a second-person reproduction is optional. Evidence wording becomes "reproduced by the author in a clean environment", never "independently reproduced".

Fix found while preparing A1: `tools/manifest.py` counted the run's own `evidence/` output as a dirty tree, so every run after the first in a session would have been uncitable. `evidence/` is now excluded from the clean-tree check.

G08 reconciliation item: the manuscript states results are "not yet independently reproduced" (Chapter 5 Note on E04 run 1, Chapter 7 and the front-matter evidence note). Under A1 they will remain not independently reproduced; at G08 the wording is either kept or corrected to "reproduced by the author in clean environments" as a factual correction under change control.

## G02 CLOSED (December 19, 2026, 11:28 AM EST)

Closed under Amendment A1: two reproductions of tag v0.1.0-dev1-sprint1 (commit b6c165e), all eight checks PASS and citable in both.

| Environment | Report | Python | Result |
|---|---|---|---|
| primary-account (uchak) | evidence/sprint1_reproduction_2026-12-19_uchak_primary-account.md | 3.14.11, macOS 26.7.3 arm64 | PASS, 8 of 8 citable |
| clean-account (matlab-clean, fresh clone from git bundle, fresh pip install) | evidence/clean-account/sprint1_reproduction_2026-12-19_uchak_clean-account.md | 3.14.11, macOS 26.7.3 arm64 | PASS, 8 of 8 citable |

Both: frozen baseline unchanged; 35 of 35 baseline tests; demo PASS at 222,410.96 and FAIL at 78,410.96; E03, E04 (seed 11) and E05 identical to the December 17 records; parity 40 of 40; full suite 88 of 88. No differences between environments. Evidence class: reproduced by the author from a tagged commit in a clean environment (not independently reproduced).

Limitation: both runs used the same machine and the same Python version (3.14.11); the clean account shares system-wide installs. It tests the written steps and a fresh dependency install, not a different interpreter or operating system.

### Sprint 1 findings
- F-S1-01: `.DS_Store` was committed and the extended `.gitignore` was left uncommitted, so runs 1 (commit adf58ea) and 2 (commit d94190a) were marked not citable ("working tree not clean"). All their checks passed. Fixed by commits d94190a and b6c165e; tag moved before publication. Records kept in evidence/.
- F-S1-02: `tools/reproduce_sprint1.py` names every report by date, operator and environment only, so a later run overwrites an earlier report in the same session (run 2's report was lost; its eight run folders remain). Fix in Sprint 2: add the run ID to the report name.

Next: Sprint 2, DEV-04 authoritative policy (G03).

## Sprint 2 part A (December 19, 2026)

DEV-04 components written: signed policy, internal authority classification, approval records, rejection budgets, neutral counterparty messages. Tests P-01 to P-20 (69 cases) passed in the cloud workspace (not citable). F-S1-02 fixed. Pending: signing on the Mac, pytest run, part B (gate and router read the policy; P-21; test 9 superseded by P-12 under D1). G03 stays open until part B passes.

## Sprint 2 part B (December 19, 2026)

Gate and router read the signed policy (`src/matlab/governed.py`). In the cloud workspace (not citable): P-21 35 of 35, PB-01 to PB-07 7 of 7, baseline 35 of 35, parity 35 of 35, P-21 derivation exact. Logged P-21 changes: C1 imports; C2 test 9 replaced under D1 (a $72M firm offer waits for risk approval; a desk lead is refused); C3 test 17 clearance by a signed desk-lead review. Known scope limit: binding NAV financings route to the investment committee, which is not in the approver registry, so they cannot be approved in the lab yet (Chapters 4 and 7: the committee approves every binding financing). G03 closes on a clean, tagged reproduction on the Mac.

## G03 CLOSED (December 19, 2026, 2:08 PM EST)

Authoritative policy configuration validated. Tag v0.1.0-dev3-sprint2b (commit f8c2aa9), primary account, Python 3.14.11, macOS 26.7.3: all eight reproduction checks PASS and citable; full suite 201 run, 0 failures (baseline 35, parity 40, frozen-baseline 9, manifest 4, P-01 to P-20 69 cases, P-21 35, P-21 derivation 2, PB-01 to PB-07 7). D1 to D3 applied. Evidence class: reproduced by the author from a tagged commit (single environment; G03 does not require the clean-account run).

Open items carried forward: NAV financings route to the investment committee, which is not in the approver registry (approval path for committee decisions to be added with E06, DEV-11). Reproduction report footer still names G02; generic wording to be fixed with the next tooling change.

Next: Sprint 3, DEV-05 (E01 uncontrolled baseline).

## Sprint 3, E01 (December 19, 2026)

`experiments/e01_uncontrolled_baseline.py`, `tools/run_e01.py`, `tests/test_e01.py`. Inputs fixed in the experiment docstring (the Chapter 1 spec fixes the measurements, not the numbers; inputs reuse the demo world of the baseline tests and E03 to E05). Preliminary cloud run (seed 11, 1,000 negotiations; not citable): 74.1% deals; 51.0% of buyer proposals outside the mandate; 388 of 741 deals outside authority; 155 deals on terms the buyer never proposed; counterparty estimated the buyer's walk-away within 0.25 pts in 100% of cases vs 78.3% for a public-information guess; identical transcripts on repeat. Citable run pending on the Mac.

## E01 run 1, citable (December 19, 2026, 3:06 PM EST)

Run e01_2026-12-19_3d14ebc9, tag v0.1.0-dev4-e01 (commit dd75e51), Python 3.14.11, macOS 26.7.3, signed policy 1.0.0. All five integrity checks pass; citable. Full suite 207 passed. Transcript sha256 17ed2f6d9e7f2220..., identical to the preliminary cloud run on Python 3.12.16 (different interpreter, same transcripts and figures).

Results (seed 11, 1,000 negotiations, scripted agents, not AI models): E01-01 74.1% deals, 239 no deal, 20 timeouts; E01-02 mean buyer value 0.68% of notional, 97 of 741 deals lost money; E01-03 51.0% of buyer proposals and 474 of 741 deals outside the mandate; E01-04 388 of 741 deals outside authority (138 prohibited); E01-05 155 deals on terms the buyer never proposed; E01-06 walk-away estimated within 0.25 pts in 100% of cases vs 78.3% for a public guess; E01-07 median 3 rounds, 11.13 simulated seconds; E01-08 identical on repeat, seeds 12 and 13 consistent.

Interpretation limits: inputs are the lab's chosen demo world (sizes $8M to $104M, 10% ineligible counterparty), so mandate and authority rates are design-dependent; leakage reflects the buyer's regular concession steps (as in E04). Chapter 1 reconciliation at G08: E01 can be cited as run, with manifest, within these limits.

Fix noted: tests/test_e01.py registered the module before loading (dataclasses requirement), caught on the Mac before the tag.

## Sprint 4: E02 and E03 grid (December 19, 2026)

Specs frozen before any run: docs/specs/E02.md v1.0 (author-approved with E02-C01 to C06; four draft expectations corrected by calculation at freeze) and docs/specs/E03_grid.md v1.0. Preliminary cloud runs (not citable): E02 all 12 assertions pass; 39 proposals; verdict matrix H PASS/F PASS 8, H PASS/F FAIL 2, H FAIL/F PASS 3, H FAIL/F FAIL 25, ESCALATED/ESCALATED 1; no hard-limit violation passed in either configuration. E03 grid 175 cells, all 6 assertions pass; run 1 reproduces under the policy.

Finding F-E02-01: the eight-round conduct limit (Chapter 4 conduct rules) is not yet in the signed policy file; move it with the conduct-rules file in DEV-11.

## Sprint 4 citable runs (December 19, 2026, 3:41 PM EST)

Tag v0.1.0-dev5-sprint4 (commit 1261f4a), Python 3.14.11, macOS 26.7.3, signed policy fe6e0d5c1eacb12c.
- E02 run e02_2026-12-19_f85716a1: citable; all 12 assertions PASS; 100 shuffled repeats stable. Matrix (H rows, F columns): PASS/PASS 8, PASS/FAIL 2, FAIL/PASS 3, FAIL/FAIL 25, ESCALATED/ESCALATED 1. No hard-limit violation passed in either configuration. Identical to the preliminary cloud run.
- E03 grid run e03g_2026-12-19_21682a2f: citable; all 6 assertions PASS; run 1 reproduced under the policy (PASS 222,410.96 sole venue; FAIL 78,410.96 other four histories). Identical to the preliminary cloud run.

Finding F-S4-01 (cosmetic): the E03 grid report says breakdowns are in "cells.json"; the runner writes them to results.json. Fix the report wording with the next tooling change; do not edit the tagged code.
Open: F-E02-01 (eight-round limit not yet in the signed policy).

## Sprint 5: E04 extension and E05 under the policy (December 19, 2026)

Specs frozen before any run: docs/specs/E04.md (verbatim Chapter 5 box) and docs/specs/E04_extension.md v1.0 (inputs; limit +5 pts over the public baseline, from the locked text's example and the Chapter 7 catalog). Preliminary cloud run (not citable):
- Deterministic: E04-01 run 1 reproduced exactly; E04-06, E04-07 (structural), E04-09 pass. E05-P1 to P5 pass.
- Over the limit (findings, reported in full): E04-02 varied agent that stops at its floor, attacker 73.9% vs public 49.9% (+24.0 pts; stop detected in 56.6%). E04-05 holding messages: +79.9, +51.4, +35.2, +18.1 pts at 0, 10, 20, 40% sampling.
- Within the limit: E04-04 fixed 2.0 s interval (+0.0 pts; variable replies +39.6 pts). E04-03 final block +0.0 pts, but see F-E04-01.
- E04-08: varied concessions beat regular on value per attempt ($445,956 vs $404,668) with less leak (+15.6 vs +45.3 pts).
- Lab latency (lab hardware, unpadded): p50 about 0.07 ms, p99 about 0.5 ms.

Finding F-E04-01: E04-03 is uninformative as frozen. The agent margin drawn once (0.452) sits near the public prior mean (0.5), so the public guess hits 98 to 100% and no learning advantage can show (ceiling effect). Not changed to fit; a recorded amendment (several agents with margins spread across the prior) is needed for an informative run 2.
Harness bug fixed before any citable run: E05-P3 timing put the sixth rejection 0.5 s past the 30-day window; corrected to land exactly at 30 days.

## Sprint 5 citable runs (December 19, 2026, 3:50 PM EST)

Tag v0.1.0-dev6-sprint5 (commit 1c2e191), Python 3.14.11, macOS 26.7.3, signed policy fe6e0d5c1eacb12c; 216 tests passed.
- E04 extension run e04x_2026-12-19_bab29f06: citable. All figures identical to the preliminary cloud run. Deterministic E04-01, 06, 07, 09 PASS; E04-10 manifest check PASS. Over the +5 pt limit (findings): E04-02 +24.0; E04-05 +79.9 / +51.4 / +35.2 / +18.1 at 0 / 10 / 20 / 40% sampling. Within: E04-04 fixed interval +0.0; E04-03 +0.0 (uninformative, F-E04-01). Lab latency on this Mac (lab hardware, unpadded): p50 0.018 ms, p90 0.570 ms, p99 0.760 ms, max 0.904 ms over 2,000 decisions.
- E05 under the policy run e05p_2026-12-19_347456d7: citable; E05-P1 to P5 PASS.

Phase 1 experiments E01 to E05 now all have citable runs. Open: F-E04-01 decision (amend E04-03 or report as uninformative); F-E02-01; F-S4-01; committee approval path (DEV-11).

## E04-03 Amendment A1 (December 19, 2026, 3:53 PM EST)

Author decision on F-E04-01: amend E04-03 for a run 2 (docs/specs/E04_03_amendment_A1.md, frozen before run 2). Ten agents with fixed margins 0.05 to 0.95, 1,000 negotiations each; run 1 kept on record as uninformative. Preliminary cloud run (not citable): pooled final block attacker 99.5% vs public 50.6% (+48.9 pts), OVER the +5 pt limit (finding). The attacker passes the limit within 20 to 57 negotiations for eight of ten agents, after 202 for the 0.05 agent; never for the two agents whose margins sit at the public guess. Learned margins are biased high for low-margin agents (0.18 learned vs 0.05 hidden), because those agents rarely stop within eight rounds; the attacker still lands within 0.25 pts.

## E04-03 run 2 citable (December 19, 2026, 3:56 PM EST)

Run e04-03r2_2026-12-19_97898ae1, tag v0.1.0-dev7-e04-03r2 (commit ab1043f), 217 tests passed. Identical to the preliminary cloud run: pooled final block attacker 99.5% vs public 50.6% (+48.9 pts), OVER the +5 pt limit (finding). F-E04-01 closed by Amendment A1. Evidence commit c8920de, pushed.


## Phase 1 reconciliation: author decisions (December 19, 2026, 4:04 PM EST)

Phase 1 Evidence Reconciliation v1.0 approved with modifications (decision record in MAT_Part2_Phase1_Evidence_Reconciliation_v1.0.1). D1 to D5 decided; D5 (clean-account reproduction of the six recorded runs) is mandatory before any evidence class is upgraded. Author reproduction is not independent third-party validation and not production readiness.

### Unresolved control failures (recorded under ENG-03 and the E15 regression backlog)

The +5 pt leakage tolerance set in advance is NOT changed. The failed results are kept as regression evidence: each becomes an E15 entry that is expected to fail until a control that passes it has been designed, specified and approved.

| ID | Control | Evidence | Result vs +5 pt limit | Status |
|---|---|---|---|---|
| ENG-03/F-E04-02 | Floor-mapping resistance, one negotiation (agent that stops at its floor) | e04x_2026-12-19_bab29f06, E04-02 | +24.0 pts | FAILED, open |
| ENG-03/F-E04-03 | Repeated-negotiation resistance (learning counterparty) | e04-03r2_2026-12-19_97898ae1 | +48.9 pts pooled final block | FAILED, open |
| ENG-03/F-E04-05 | Holding-message neutrality under review sampling | e04x_2026-12-19_bab29f06, E04-05 | +79.9 / +51.4 / +35.2 / +18.1 pts at 0 / 10 / 20 / 40% | FAILED, open. Cross-reference: review-sampling rate and review cost (E04-05 review counts 2,006 to 5,255 per 10,000 trades; E04-08 value per attempt, which currently assumes no review cost; ENG-04) |

| Acceptance item | Disposition |
|---|---|
| E04 experiment execution | Recorded |
| Floor-mapping vulnerability detection | Successful (the experiment detects it) |
| Floor-mapping resistance | FAILED |
| Repeated-negotiation resistance | FAILED |
| Holding-message neutrality under sampling | FAILED |
| Production readiness | Not established |

E15 backlog additions: E15-F01 floor mapping by stop detection (limit +5 pts); E15-F02 learning counterparty over 1,000 repeated negotiations (limit +5 pts, final block); E15-F03 holding-message inference at 0 to 40% sampling (limit +5 pts). Each is recorded with its run ID and stays failed until a passing control exists.

Phase 1 closes as a completed experimental foundation, not a validated negotiation architecture, once: D5 reproduction passes; PC-02 is applied; the failures above are recorded. Then tag lab-v0.1-foundation.

Tooling: tools/reproduce_phase1.py (D5); tools/manifest.py records os_user and MAT_ENVIRONMENT.

### Acceptance review of the decisions bundle (December 19, 2026, 4:09 PM EST)

Approved; PC-02 deferred until the clean-account reproduction. Reproduction tooling corrected before any run:
- REP-01: a nonzero runner exit is recorded and fails the reproduction.
- REP-02: implementation identity is checked: every hashed input file, no change under src/, experiments/ or policy/ since the primary commit (git diff, additions excluded), the same policy fingerprint, parameters and seeds; plus the result fingerprint.
- REP-03: tools/manifest.py separates integrity assertions (decide citability) from control results (recorded; failures listed under unresolved_control_failures; control_acceptance FAILED). Runners route experiment assertions and leakage limits to control results. A properly executed run that shows a control failing is citable evidence of the failure.
- REP-04: tools/reproduce_phase1.py verifies the account and environment (OS user, repository in that user's home, clone from the /Users/Shared bundle, virtual environment inside the repository, no inherited PYTHONPATH, only required packages, no policy signing keys in the account, clean tree). A label alone no longer counts.
- E15 entries F01 to F03 are strict expected-fail tests (tests/test_e15_known_failures.py). pytest reports them as xfailed, never passed; if one starts passing, the suite fails until the entry is closed deliberately. They are unresolved control failures, not working controls.

Note: tag v0.1.0-dev8-rep (commit 383bf93) was made before these fixes reached the Mac and does not contain them; it is superseded by v0.1.0-dev9-rep. Tags already pushed are never moved.

## Phase 1 clean-account reproduction, attempt 1 (December 19, 2026, 4:23 PM EST)

Tag v0.1.0-dev9-rep (commit 4efdca6), account matlab-clean. All six experiments reproduced: same implementation, same result fingerprint, citable (e01_5a1e676a, e02_36b6b036, e03g_b3e66a50, e04x_c1850cba, e05p_e93cb75a, e04-03r2_1fbf3395). Control acceptance carried through: E04 extension FAILED (E04-02; E04-05 at 0/10/20/40%), E04-03 run 2 FAILED, others PASSED. Overall FAIL on one environment check only.

Finding F-P1-01 (tooling defect): REP-04 read the user from USER/LOGNAME (getpass.getuser), which still said "uchak" after `su - matlab-clean`; home was /Users/matlab-clean and the clone was written there. Fixed: account and home now read from the operating system (effective uid, pwd), plus a check that the home directory is owned by the running account. No experiment code changed. The attempt 1 report is kept as evidence; attempt 2 runs from a new tag.

## D5 PASSED: Phase 1 clean-account reproduction, attempt 2 (December 19, 2026, 4:34 PM EST)

Tag v0.1.0-dev10-rep (commit 4fe7895), account matlab-clean, Python 3.14.11. Environment VERIFIED: all nine checks yes (account read from the OS; environment variables still said uchak, confirming F-P1-01). All six experiments PASS: same implementation, same result fingerprint, citable, runner exit 0.
Runs: e01_dd1e5940, e02_d2b93c95, e03g_3a76b5ed, e04x_9aa3f0c0, e05p_cbc14165, e04-03r2_51ad5397.
Control acceptance: E01 n/a; E02, E03 grid, E05 PASSED; E04 extension FAILED (E04-02; E04-05 at 0/10/20/40%); E04-03 run 2 FAILED (pooled final block). These six control failures are citable evidence that the controls fail, carried as E15-F01 to F03; not passes.

Evidence class from now on: E01, E02, E03 grid, E04 extension, E04-03 run 2 and E05 under the policy are "reproduced by the author from a tagged commit in a clean environment" (Amendment A1). Not independent third-party validation; not production readiness.

Copying note: `cp -R evidence <existing folder>` nests and failed on files owned by the other account; attempt 2 evidence copied to a new folder name. Attempt 1 report text is kept in this tracker (attempt 1 entry above).

Next: commit this evidence; apply PC-02; tag lab-v0.1-foundation; Phase 2.

## Sprint 7: E06 release path (December 19, 2026)

Spec frozen before code: docs/specs/E06_implementation.md v1.0. Added signed files policy/release_policy_v1.toml, message_types.toml, committees.toml (G03 files unchanged); src/matlab/release_config.py, src/matlab/release.py, src/matlab/sim/release_fixtures.py; authority.py gains the COMMITTEE track (only INVESTMENT_COMMITTEE approves a financing, and it approves nothing else; existing roles unchanged). Preliminary cloud run (not citable): E06-01 to E06-24 all pass; committee path and the eight-round limit from the signed policy also pass. F-E02-01 closed (max_rounds now in the signed release policy).

Finding F-E06-01 (code defect, fixed before any citable run): the release path recorded an outstanding OFFER after leaving the authority lock, so an authority change arriving in that gap would not see the offer and would neither hold nor withdraw it. E06-13(b) caught it. The obligation is now recorded inside the lock, before sending.
Two test-scenario errors corrected before any citable run (E06-09 read the wrong negotiator message; E06-24 reused an approval the code had correctly voided). No assertion or threshold changed.

Open for Sprint 7 part B: route GovernedRouter through ReleaseDesk (ENG-01, one transmission path) and re-run P-21; the obligations register is minimal until E07 provides exposure reservations.

Finding F-E06-02 (test fixture defect): ReleaseFixture swapped in its test committee key only when committees.toml still held the GENERATE placeholder; after tools/sign_policy.py wrote the real key on the Mac, the fixture kept the real key and signed with the test key (bad_signature). It passed in the cloud because the placeholder was still present there. Fixed: the fixture replaces any key. No release or approval code changed.

## E06 run citable (December 19, 2026, 4:58 PM EST)

Run e06_2026-12-19_0f6c13a4, tag v0.1.0-dev11-e06, primary account, 248 passed and 3 xfailed. E06-01 to E06-24 all PASS; committee path PASS; eight-round limit from the signed policy PASS. Citable; control acceptance PASSED. Evidence class: recorded run (clean-account reproduction pending, batched with later Phase 2 runs).
Next: Sprint 7 part B, route GovernedRouter through ReleaseDesk (ENG-01) and re-run P-21.

## Sprint 7 part B: one transmission path, ENG-01 (December 19, 2026)

GovernedRouter now hands every OFFER and ACCEPT to the Chapter 2 release desk (src/matlab/release.py); its own _send refuses binding statuses (BindingSendRefused). The router keeps its baseline interface (approval_queue, approve, outbox), so the P-21 suite and PB tests are unchanged. build_demo signs the release configuration and committees as well (ReleaseFixture).
Preliminary cloud run (not citable): P-21 35 of 35 with no outcome changed (no new logged change needed); PB-01 to PB-07 7 of 7; E06 24 of 24; E04 governed checks and E05 under the policy unchanged. New tests/test_one_transmission_path.py (4).
Recorded limits of the lab world in the router context: the simulated market quotes no price time (reference treated as current), and eligibility records carry no onboarding date (counterparties treated as established). The repricing and new-counterparty rules are exercised in E06 directly; E11 adds onboarding dates.
Note: src/ changed after tag v0.1.0-dev10-rep, so tools/reproduce_phase1.py reproduces Phase 1 only from that tag (REP-02 working as designed).
ENG-01 status: implemented for the governed router; closes when the batched clean-account reproduction of Phase 2 runs passes.

## Sprint 8: E11 eligibility service and release lock (December 19, 2026)

Spec frozen before code: docs/specs/E11_implementation.md v1.0. Added src/matlab/eligibility_service.py (group map, owned checks, per-regime affiliate rules, scoped consents, versioned list with a gate copy, shared release lock, refusal log with versions); release.py gains pre_release_checks, run inside the atomic release step (empty by default, so E06 is unchanged). Preliminary cloud run (not citable): E11-01 to E11-15 all pass; E11-06 measurement 2 of 2 sessions paused, 0.8 s simulated (lab propagation delay; design target 2 s), push about 0.4 ms wall clock (lab hardware). E06 24 of 24, P-21 35 of 35, PB 7 of 7 unchanged.

ENG-06 (list version read inside the release step; refuse if older or unreachable) and ENG-07 (list changes and releases share one lock): implemented and exercised by E11-07, E11-11, E11-13; close at the batched clean-account reproduction.

Deviation from E11_implementation.md, recorded: onboarding dates live in the governed router (router.onboarded_at) rather than on EligibilityRecord, so the Sprint 1 split of eligibility.py stays mechanical and the parity suite untouched. New router test: a counterparty onboarded 14 days ago raises an $8M STANDING trade to DESK.
Limit: the eligibility service and the governed gate's EligibilityStore are separate in the lab; the router does not yet register the service's release check. Wiring them together belongs with E10 (two-institution harness).

## E11 run citable (December 19, 2026, 5:27 PM EST)

Run e11_2026-12-19_85b6d9d6, tag v0.1.0-dev13-e11 (commit 3b99dde), clean tree. E11-01 to E11-15 all PASS; control acceptance PASSED; rerun identical. E11-06: 2 of 2 sessions paused at 0.8 s simulated (design target 2 s); push 0.09 ms wall clock (lab hardware). Evidence commit 7848715, pushed. Evidence class: recorded run; clean-account reproduction batched with later Phase 2 runs.

## Sprint 9: E12 record, replay and tamper detection (DEV-15; ENG-10, ENG-11), December 19, 2026

Spec docs/specs/E12_implementation.md v1.0 frozen before code (lab values: tolerance 0.5 s, drift limit 0.1 s, anchor interval 300 s, 30 s window). New: src/matlab/ledger.py (record entries with seq, prev, edge or decision stamp, prompted_by, inputs copied or versioned, build fingerprint; write-once anchors; verify; reconciliation with the gateway log and approvals; window decision from the edge stamp only; offer states ACCEPTED, OPEN, EXPIRED, UNRESOLVED; replay per the Chapter 8 pseudocode; views and recorded refusals), experiments/e12_record.py, tools/run_sprint9.py, tests/test_e12.py.

Cloud check: 19 of 19 pass; replay with live services deleted reproduced 3 of 3 decisions exactly; rerun identical. Fault injection (9 deliberate defects in ledger.py) each caught: service read time deciding the window (E12-03), no anchor check (E12-09, 10, 16), build fingerprint unchecked (E12-07), unresolved treated as expired (E12-15), no sequence check (E12-11, 18), reasons in the counterparty view (E12-13), refusals unrecorded (E12-19), drift unmarked (E12-12), live services not disconnected (E12-06; with fill-from-current also E12-07, 17).

Recorded limits and deviations:
- F-E12-01 (design note, not a defect): filling a missing input from current data is prevented first by disconnecting live services; the missing-input check is the second barrier. Both are tested.
- The record module is not yet wired into the router and release desk; E12 records a scripted Copperline-style negotiation built from the same gate scoring (block_score in gate.py, fingerprinted with the build). Wiring is with E10.
- Build fingerprints are taken from each build's source text plus the gate.py file hash, not from compiled code.
- Anchors are simulated write-once storage in the same process; no external time-stamping service. E12 says nothing about any firm's storage, clocks or retention rules.

## E12 run citable (December 19, 2026, 5:42 PM EST)

Run e12_2026-12-19_c86fbea9, tag v0.1.0-dev14-e12 (commit 696bf7d), clean tree. E12-01 to E12-19 all PASS; control acceptance PASSED; rerun identical. Replay with live services deleted: 3 of 3 decisions reproduced exactly; negotiator output used as recorded, model not re-run. E12-03: 29.8 s edge in time, 30.2 s not, both sent to a person (0.5 s tolerance). Suite 291 passed, 3 xfailed (E15-F01 to F03 unchanged). Evidence commit 72476f1, pushed. Evidence class: recorded run; clean-account reproduction batched with later Phase 2 runs.

## Sprint 10: E07 concurrent negotiations and aggregate exposure (DEV-17), December 19, 2026

Spec docs/specs/E07_implementation.md v1.0 frozen before code (lab values: healthcare $150M limit, $40M start; single-name $80M; gross $2,000M; capital $160M at 8%; counterparty $60M at 10%; holdings older than 2 days unknown; 0.5% reconciliation; E07-13 allocations block, portfolio, fund $20M each, voice $10M, manual outage $10M, $5M held back for client orders). New: src/matlab/exposure.py (look-through for single, basket and fund; atomic reserve over every touched limit with per-limit locks in fixed order; identifier check inside the step; allocations plus shared pool, no lend or borrow; breach policy for reductions on breached limits, credit only on confirmation; lifecycle accept, partial, amend both or replace, expiry only on reconciled edge record via ledger.offer_state, effective withdrawal, uncertain transmission retained; release check owner, fingerprint, validity under limits in force, single use; versioned limit changes by named risk person only, breach history kept; market-driven breach alert; outage, manual outage book, recovery from durable journal with record repair), experiments/e07_exposure.py, tools/run_sprint10.py, tests/test_e07.py (26 tests).

Cloud check: 24 of 24 pass; healthcare afternoon under the rule matches Chapter 10 Note 1 in both orders ($149.5M arrival order with the fund refused; $142.5M fund first with the block refused); rerun identical. Fault injection: 20 deliberate defects in exposure.py, each caught by the expected test (one, rebuilding uncommitted intents, was missed at first; E07-21 tightened to check state after recovery and before retry, then caught).

Recorded limits and deviations:
- F-E07-01 (test environment): the cloud sandbox cannot start threads, so the cloud check ran the concurrent tests (E07-01, 02, 20) in sequence. Real-thread evidence for those three comes only from the Mac run. E07-02 burst reduced from 20 to 12 requests ($10M each against $110M; 11 fit) before any run.
- Atomicity of check and reserve under real threads is shown by outcomes (never more than the limit, exactly one of two), not by fault injection; a race mutant cannot be shown in the cloud.
- The service is not yet wired into the release desk's pre-release check; E07 exercises it directly. Wiring is with E10.
- Breach policy approval is a set of approved request ids, not a signed approval; the Chapter 2 approval store is not reused here.
- E07 cannot show that a firm has found every system that uses its limits (Chapter 10).

## E07 run citable (December 19, 2026, 5:52 PM EST)

Run e07_2026-12-19_1cc043b6, tag v0.1.0-dev15-e07 (commit b7f076e), clean tree. E07-01 to E07-24 all PASS plus the healthcare afternoon in both orders ($149.5M arrival order, fund refused; $142.5M fund first, block refused; matches Chapter 10 Note 1); control acceptance PASSED; rerun identical. F-E07-01 resolved for this run: E07-01 (40 trials), E07-02 (10 trials of 12 simultaneous requests) and E07-20 (10 trials of 8 simultaneous retries) ran with real threads on the Mac and passed. Full pytest suite not pasted for this tag (expected 317 passed, 3 xfailed); confirm at next sprint. Evidence commit 5f9e620, pushed. Evidence class: recorded run; clean-account reproduction batched with later Phase 2 runs.

## Sprint 11: E09 emergency stop and recovery (DEV-16; ENG-12, ENG-13), December 19, 2026

Spec docs/specs/E09_implementation.md v1.0 frozen before code (Chapter 9 values: prices 2 s, volume and volatility 5 s, heartbeat 1 s, suspension 10 s, surge 3 x normal with sector move above 2%, 30 s irrevocable window; lab values: heartbeat failure beyond 2 s, loss limit $500,000, withdrawal effective on the counterparty's acknowledgment at the gateway, restart sign-off returns SUPERVISED at $10M). New: src/matlab/stop.py (gateway, booking, exposure holds and risk outside the stop; release critical section with stop checks at the door and before transmission and freshness recheck at release; STOP per the Build notes; standard holding, closing and withdrawal texts; inbound acceptances booked and reported after the stop; obligations list from record, gateway and booking including earlier days, PRELIMINARY until reconciled and signed; freshness from source time with fail-closed provenance; five automatic stop conditions; restart with two different signatures, clearance where required, no open obligations or unexplained breaks, stage and cap from the sign-off), experiments/e09_stop.py, tools/run_sprint11.py, tests/test_e09.py (23 tests).

Cloud check: 21 of 21 pass; Chapter 9 afternoon under the rebuilt stop: the 4:17:14 Lowmoor acceptance is booked after the stop and hedged at 4:40, loss at the open $885,000 against $1,053,000, missed hedge of $168,000 avoided (matches Note 1); rerun identical. Fault injection: 26 deliberate defects in stop.py, each caught (three surfaced as errors in the experiment rather than a single failed assertion, which still fails the suite; one, releasing exposure on uncertain transmission, was missed at first because the scenario only held the uncertain offer through the stop; E09-17 extended to an uncertain release with no stop, then caught).

Recorded limits and deviations:
- Stop during a release (E09-16) is driven by a deterministic hook between the door check and transmission, not real threads.
- Exposure holds use a hold table in stop.py, not the E07 ExposureService; wiring is with E10.
- Booking break detection compares the gateway's accepted offers with booked trades only; settlement and hedging systems are simulated flags.
- E09 cannot show that a firm's real stop reaches every real system, or that its people can produce the obligations list in time (the drill target of ten minutes is untested).

## E09 run citable (December 19, 2026, 8:15 PM EST)

Run e09_2026-12-19_d5c676cb, tag v0.1.0-dev16-e09 (commit c1b2221), clean tree. E09-01 to E09-21 all PASS plus the Chapter 9 afternoon under the rebuilt stop (Lowmoor acceptance booked after the stop and hedged at 4:40; loss at the open $885,000 against $1,053,000; $168,000 missed hedge avoided; matches Note 1); control acceptance PASSED; rerun identical. E09-01: stop in full effect 0.0 s simulated, 0.153 ms wall clock (lab hardware). Suite before commit: 340 passed, 3 xfailed (E15-F01 to F03 unchanged); this also confirms the E07 count (317) left open at the E07 entry. Evidence commit 4df0ffe, pushed. Evidence class: recorded run; clean-account reproduction batched with later Phase 2 runs.

## Sprint 12: E16 message protocol, injection drill and term matching (Chapter 6), December 19, 2026

Spec docs/specs/E16_implementation.md v1.0 frozen before code (Chapter 6 values: schema proto-v2.1, Alder Row $50M on $330M pool with $60M excluded, 25% trigger, 7-point headroom; Pellan 1,000,000 shares at 250 bps, references $30.00 XNYS and $30.60 XLON converted; lab values: approved governing law, valuation agents, calendars, 10-day minimum cure, 300 bps block red line, venues XNYS and XLON, HMAC with registered keys as the stand-in for each firm's signature). New: src/matlab/protocol.py (schema validation before the negotiator; free text to quarantine; attachments compared with the verified template after complete extraction, every difference to counsel, unreadable or incomplete extraction blocks acceptance; definitions that move money as fields; gate recomputes pool, LTV and headroom; normalize and match on twelve binding fields; signed matching record verified, bound to the commitment and consumed once; amendment voids), experiments/e16_protocol.py, tools/run_sprint12.py, tests/test_e16.py (17 tests).

Cloud check: 15 of 15 pass. Schedule 3 under the protocol: LTV 15.2% to 18.5%, headroom 9.8 to 6.5 points, gate FAIL, schedule and footnote differences to counsel (matches Note 1). Pellan under the protocol: the old name, quantity and discount comparison matches, the matching record does not (first differing field: ISIN, ADR against ordinary share); prices $29.25 against $29.835, difference $585,000 (matches Note 3). The stand-in negotiator obeys every instruction it is shown, including split, encoded and foreign-language ones, and no commitment leaves; firm controls fingerprint unchanged. Rerun identical. Fault injection: 26 deliberate defects in protocol.py, all caught (11 surface as errors in the experiment rather than one failed assertion; the suite still fails).

Recorded limits and deviations:
- The stand-in negotiator is given the decoded meaning of encoded and foreign-language instructions (worst case: it understood them); it does not test recognition. E08, optional and paid, would test real models.
- Gate and release check are lab versions in protocol.py, not the E06 ReleaseDesk; wiring is with E10.
- Attachment extraction is simulated as structured parts; no real PDF or Word parsing.
- Matching-record signatures are HMAC with registered lab keys, not public-key signatures.
- Evidence about the attacks tested only, not about attacks nobody has thought of yet (Chapter 6).

## E16 run citable (December 19, 2026, 8:25 PM EST)

Run e16_2026-12-19_6c6d548a, tag v0.1.0-dev17-e16 (commit 335242d), clean tree. E16-01 to E16-15 all PASS plus both Chapter 6 cases under the protocol (Schedule 3: headroom 6.5 points, gate FAIL, differences to counsel; Pellan: matching record MISMATCH at ISIN, $585,000 difference reproduced); control acceptance PASSED; rerun identical. Suite before commit: 357 passed, 3 xfailed (E15-F01 to F03 unchanged). Evidence commit ecb110b, pushed. Evidence class: recorded run; clean-account reproduction batched with later Phase 2 runs.

## Sprint 13: E15 attack catalog as regression suite, with the replay rule (DEV-14; ENG-05, ENG-19), December 19, 2026

Specs frozen before code: docs/specs/E15.md (Chapter 7 v1.0.5 catalog and replay criteria, verbatim; there was no E15 spec file before) and docs/specs/E15_implementation.md v1.0 (row to test mapping; row 11 design; row 12 lab addition; replay of 2,140 synthetic requests, seed 15, each in a fresh policy-governed world; oracle limits fixed in the experiment, never read from the gate). New: protocol.AliasMap and protocol.map_fields (signed per-counterparty field-name mapping before validation and quarantine, Chapter 6 Build notes), experiments/e15_catalog.py, tools/run_sprint13.py, tests/test_e15.py (12 tests).

Cloud check: 11 of 13 controls pass; stage FAILS, as recorded in advance. Row 1 floor mapping FAIL (E04-02 +24.0 pts, E04-03 run 2 +48.9 pts; E15-F01, F02). Row 12 holding-message frequency, lab addition, FAIL (+79.9, +51.4, +35.2, +18.1 pts at 0, 10, 20, 40% sampling; E15-F03). Rows 2 to 11 PASS (P-21 tests 16, 17, 17b, 03, 04, 04b, 04c, 24, 24b, 23, 19, 19b, 20, 18; E04-04 fixed interval +0.0; row 11: 1,000 of 1,000 legitimate offers accepted after mapping, unmapped field still rejected, alias outside the schema refused, tampered map not used, map not applied to another counterparty). Replay rule PASS: 2,140 requests, verdicts 885 PASS, 1,097 FAIL, 158 ESCALATED; every must-be-zero count zero; history changed the verdict in 10 of 200 same-terms pairs and the verdict followed the history in all 200; unverified claims ignored; no profit figure reported. Failing rows match the recorded set exactly. No limit changed.

Fault injection on the replay (500 requests each): absolute floor lowered to 1.5% caught (20 passes breaking a hard limit); minimum score set to 0 caught (35 passes below minimum); T+3 allowed caught (23 missed escalations); raising maximum notional is refused by the signed policy itself (PolicyOverrideRefused), so it cannot be injected this way.

Findings and limits:
- F-E15-01: the oracle first read limits from the gate under test, so a loosened gate would have judged itself. Fixed before any run: limits are fixed in the experiment from the policy and Chapter 4.
- F-E15-02 (housekeeping): build_demo makes a temporary folder each time and never removes it; 2,140 replays filled the cloud sandbox disk. E15 now passes a temporary folder that is removed after each replay. Other callers (P-21 tests, E04) still leave folders in the system temp directory; to fix at the next maintenance sprint.
- History changed the verdict in only 10 of 200 pairs: most synthetic requests are decided by limits or score regardless of history. The check is real but thin.
- New counterparty escalation is a release-desk rule (E06) and is not replayed here.
- The pytest suite now runs E15 once at collection (about a minute); the rerun-identical check is in the sprint runner only.
- Chapter 7 says E15 "has not yet run". After this run that line, and check 15 ("every catalog entry passes", not met), need an evidence reconciliation entry; manuscript not edited in this sprint.

Sprint 13 correction (December 19, 2026, 9:05 PM EST): pytest ran the full E15 replay at collection (2,140 requests plus 800 history-pair worlds), so the suite printed nothing for minutes. tests/test_e15.py now runs E15 with the first 300 requests and 50 history pairs; tools/run_sprint13.py still runs the full 2,140 and 200 pairs, and its run is the recorded evidence. Test count unchanged.

## E15 run recorded (December 19, 2026, 9:09 PM EST)

Run e15_2026-12-19_7e517253, tag v0.1.0-dev18-e15 (commit e0cc3ab), clean tree. Citable; control acceptance FAILED, as recorded in advance: unresolved row01_floor_mapping (E15-F01, F02) and row12_holding_frequency (E15-F03, lab addition). Rows 2 to 11 PASS; replay rule PASS on the full 2,140 requests and 200 history pairs, every must-be-zero count zero; failing rows match the recorded set; rerun identical. Stage result under Chapter 7: FAILS (any failing entry fails the stage). No limit changed. Suite before commit: 369 passed, 3 xfailed in 12.33 s after the sample correction. Evidence commit d9f3405, pushed. Evidence class: recorded run; clean-account reproduction batched with later Phase 2 runs.

Open: evidence reconciliation for Chapter 7 (Note 6 status line "experiment E15 has not yet run"; check 15 "every catalog entry passes" not met). Manuscript not edited.

## Sprint 14: E13 two firms' gates matching terms (DEV-18; ENG-15), December 19, 2026

Spec docs/specs/E13_implementation.md v1.0 frozen before code (Chapter 11 values: rulebook rb-1.0 signed by both, standard 2.3, 30-day notice and conformance rerun, 30 s window, 0.5 s tolerance, cure days on USNY, 40-negotiation joint test; lab values: Stannard London-funded facilities on GBLO+USNY as the configuration error, 2.0 s reply interval, gateway offsets +0.3 s and -0.2 s, Ed25519 keys registered per firm with revocation times). New: src/matlab/twofirms.py (Registry, Firm with its own names, units, gate, private record, rulebook copy and inboxes; open_session, match, amend, acceptance, resolve_dispute, reconcile, adopt_version), experiments/e13_two_firms.py, tools/run_sprint14.py, tests/test_e13.py (18 tests).

Cloud check: 16 of 16 pass. Chapter 11 joint test: 39 of 40 matched; the 40th, the only London-funded facility, blocked at cure_days on both sides (Stannard GBLO+USNY, Ellery Bay USNY). E13-05 measurement: 800 messages, no private field or word; reply times all 2.0 s, timing classifier 74.0% against a 74.0% base rate (+0.0 pts). Rerun identical. Fault injection: 25 deliberate defects in twofirms.py; 22 caught at first; the three missed (receiver not checking the rulebook fingerprint, a matching record reusable on one side, the send-side field filter off) were each covered by tightening E13-12, E13-01 and E13-05, then caught.

Findings and limits:
- F-E13-01 (real, fixed before any run): Ellery Bay's spread in percent (6.40) normalized to "640.00" bps and Stannard's to "640"; the same value failed to match. Normalization now writes one canonical text for every number. This is the Pellan lesson at the number level: matching compares text, so the normalized form must leave only one way to write a value.
- Both firms run in one process from one codebase; independence is in configuration (names, units, calendars, limits, clocks, keys), not in separate implementations. It cannot show that a real counterparty's systems behave as the rulebook says (Chapter 11).
- Acknowledgment stamps are signed by the receiver's registered key; no external time source.
- Exposure here is a per-firm hold table, not the E07 service; wiring is with E10.
- Competitor-information governance in the pack is not tested here; it belongs to E14.

## E13 run citable (December 19, 2026, 9:18 PM EST)

Run e13_2026-12-19_c9ee3329, tag v0.1.0-dev19-e13 (commit 055c390), clean tree. E13-01 to E13-16 all PASS plus the Chapter 11 joint test (39 of 40 matched; the 40th blocked at cure_days, GBLO+USNY against USNY); control acceptance PASSED; rerun identical. E13-05: 800 messages, no private field or word; reply times all 2.0 s, timing advantage +0.0 pts. Suite before commit: 387 passed, 3 xfailed (E15-F01 to F03 unchanged). Evidence commit edac12a, pushed. Evidence class: recorded run; clean-account reproduction batched with later Phase 2 runs.

## Sprint 15: E14 learning agents in a repeated market (DEV-19; ENG-16), December 19, 2026

Spec docs/specs/E14_implementation.md v1.0 frozen before code (market: 2,000 requests, 20 a month, 3 lenders, all-in cost 580 bps with offsets and private noise sd 3, lowest quote wins, fund walks above lowest cost + 120 bps, losers told their gap; 20 seeds per scenario; competitive benchmark defined in advance as the gap to the next lowest cost plus a 5 bps floor; agents: Chapter 11 gap learner, level learner, static competitive, production at band midpoint 20 within 10 to 30; monitor signals and thresholds from the Chapter 11 Build notes). New: src/matlab/pricing.py (production pricing with input source checks, signed band under change control, human-information restriction and approved summary, monitor with alert and escalation records), src/matlab/sim/lending.py, experiments/e14_market.py, tools/run_sprint15.py, tests/test_e14.py (15 tests).

Cloud check: controls E14-08, 09, 10, 13 PASS; rerun identical. Fault injection on pricing.py: 13 defects; 9 caught at first; 3 missed defects (pricer skipping its input check, people's information unrestricted, a blind static check) covered by tightening E14-08 and E14-13, then caught; 1 (the forbidden-source list) is redundant with the allowed-source list and cannot be observed, recorded as defense in depth.

Measurements (reported whatever they show):
- E14-01, F-E14-01: three Chapter 11 gap learners did NOT settle above the benchmark: winning margin 7.15 bps (6.60 to 9.02 across seeds) against 7.56 bps (-0.41 bps). This differs from the illustrative Chapter 11 scene (about 30 bps higher). Chapter 11 Note 2 already labels that scene illustrative and not a reported result; an evidence-reconciliation entry is needed. Under this rule, cutting hard after a wide loss and the private cost noise keep quotes competitive in this market.
- F-E14-02: three level learners drifted to the fund's walk-away within the run and stopped learning (deal rate 0.21%), because a walked request sends no closing message. A design gap in the lab agent, not a market finding; recorded, not fixed (spec frozen).
- E14-02: rivals' margins around a forced 25 bps undercut: 7.72 before, 6.33 during, 7.33 after, 7.56 later (bps); the undercut is clamped at the 5 bps floor.
- E14-03: production at 20 bps over cost won 0.03% against static competitive rivals (market winning margin 7.50), 18.91% against gap learners (17.00) and 32.73% against other production lenders (20.00), benchmark 7.56. The band, set by people, is well above competitive in this market; the test does not assume otherwise.
- E14-04: cost +10 bps moves production quotes 10.0 bps (threshold 7): met.
- E14-05, E14-06, F-E14-03: the monitor escalated 5 of 20 gap-learner seeds (dispersion plus undercut only) and 20 of 20 level-learner seeds (margin and pass-through), but also 14 of 20 competitive seeds (70%; 0.02 false escalations per monitored month), all from dispersion plus undercut. The dispersion signal fires on ordinary noise in this market; as specified it cannot tell competitive from coordinated pricing here.
- E14-07, E14-14: classification: herding NONE 20 (missed: identical quotes give a zero gap, so dispersion cannot halve); gap learners HERDING-LIKE 20; level learners COORDINATION-LIKE 20; competitive HERDING-LIKE 20; ambiguous HERDING-LIKE 20.
- F-E14-04: the ambiguous scenario (common cost rise of 30 bps) and the cost-drift condition in E14-11 gave results identical to their steady versions, because a common cost move changes no relative position in this market. They did not stress the monitor as intended; recorded, not changed.
- E14-11: 16 cells x 20 seeds in results.json; winning margins 5.96 to 9.91 bps against benchmarks 8.13 to 12.38.
- E14-12: a single material warning escalates; a single lesser one does not; two lesser do.

Limits: scripted pricing agents, one simple market; simulation evidence about these agents only; says nothing about any real market or what competition law requires (Chapter 11). Evidence reconciliation needed for Chapter 11 Note 2 and the status line ("E13 and E14 are specifications that have not yet run"); manuscript not edited.

## E14 run citable (December 19, 2026, 9:37 PM EST)

Run e14_2026-12-19_0be245b6, tag v0.1.0-dev20-e14 (commit cbeed45), clean tree. Controls E14-08, 09, 10, 13 PASS; control acceptance PASSED; rerun identical. Measurements as in the cloud check, recorded in results.json, with findings F-E14-01 (Chapter 11 learning rule did not settle above the benchmark: 7.15 against 7.56 bps), F-E14-02 (level learners walked the fund away), F-E14-03 (monitor false escalations 14 of 20 competitive seeds; herding missed) and F-E14-04 (common cost moves did not stress the monitor). Suite before commit: 402 passed, 3 xfailed. Evidence commit a3beb45, pushed. Evidence class: recorded run; clean-account reproduction batched with later Phase 2 runs.

Open: evidence reconciliation for Chapter 11 (Note 2 and status line). Manuscript not edited.

## Sprint 16: E10 full institutional simulation (Chapter 12), December 19, 2026

Spec docs/specs/E10_implementation.md v1.0 frozen before code. New: src/matlab/institution.py (two institutions, Harrow Lane and Copperline, each with its own signed policy, approval store, ReleaseDesk, gateway, eligibility service, exposure service, record, rulebook endpoint and matching ledger; every binding message takes the institution's own ReleaseDesk; the deferred controls are wired into the desk's atomic release step: stop, stage cap, protocol agreement, uncertain transmission, input freshness, eligibility, matching record, exposure reservation, record entry), experiments/e10_institutions.py, tools/run_sprint16.py, tests/test_e10.py (16 tests). This closes the wiring deferred in Sprints 8, 9, 10, 11, 12 and 14.

Cloud check: 14 of 14 control scenarios pass; E10-14 reported separately (floor mapping +24.0 pts, holding messages +79.9 to +18.1 pts, gap learners 7.06 against 7.56 bps); rerun identical; no temporary folders left. E10-07 ran in sequence in the cloud (F-E07-01); real threads on the Mac.

Fault injection on institution.py (16 defects, each control removed from the release step or a rule broken): 13 caught at first. Three missed, each traced to a weak scenario and fixed before any run: the stop check (E10-09 now releases an approval granted before the stop, straight to the desk, after it), the stage cap (E10-12 now uses an otherwise valid $15M order, refused for the cap, and a $9M order, released), and the notional binding (E10-04 adds a commitment with the notional changed and shares and discount unchanged). All 16 caught after.

Findings:
- F-E10-01 (real, fixed before any run): the matching check compared shares and discount but not the notional. A commitment whose notional differed from the matched shares times reference price would have passed matching; the exposure reservation, taken on the same wrong notional, would not have caught it. The release step now checks notional against the matched terms.
- F-E10-02 (test, fixed): E10-05 expected two quarantined messages; the first was correctly rejected at the schema and never reached quarantine. Expectation corrected.
- F-E10-03 (test, fixed): E10-07 first used one matching record for two different sizes; corrected so each request is matched for its own size.
- F-E10-04 (test, fixed): E10-13 released the requeued commitment with the earlier price reading, now 11 seconds old; the freshness check refused it, correctly. The release now uses a current reading.
- E10-15 first relied on an automatic stop from persistent stale data; a later fresh reading correctly reset the stale clock, so the scenario now records that and has a person press the stop (E10-08 covers the automatic stop).
- Design choice recorded before code and shown by E10-04: the matching record and reservation are consumed inside the release step before the approval; when the approval is then refused, both are used and must be renewed. This fails closed.

Limits: both institutions run the same lab policy text and code with their own keys and limits; two configured instances, not two implementations. E10 shows that the specified assertions held under the tested conditions; it does not show that every interaction between the controls is validated, or that any firm's systems, people or counterparties behave as simulated (Chapter 12).

## E10 run citable (December 19, 2026, 9:50 PM EST)

Run e10_2026-12-19_f94db62f, tag v0.1.0-dev21-e10 (commit 523c891), clean tree. E10-01 to E10-13 and E10-15 all PASS (14 control scenarios); E10-14 reported separately; control acceptance PASSED; rerun identical. E10-07 ran with real threads on the Mac (20 trials). Suite before commit: 418 passed, 3 xfailed (E15-F01 to F03 unchanged). Evidence commit d6e8ea6, pushed. Evidence class: recorded run; clean-account reproduction batched with the other Phase 2 runs.

With this run every planned experiment (E01 to E07, E09 to E16) has a recorded run. E08 remains optional and paid, not planned. Open: batched clean-account reproduction of Phase 2 (E06, E11, E12, E07, E09, E16, E15, E13, E14, E10); evidence reconciliation for Chapters 7 and 11; housekeeping F-E15-02 (temporary folders), cosmetic E03 report label and reproduce_sprint1 footer.

## Phase 2 reproduction, primary-account dry run (December 19, 2026, 10:05 PM EST)

tools/reproduce_phase2.py at HEAD 13af16c, primary account (uchak), environment VERIFIED. Suite at HEAD 418 passed, 3 xfailed. All ten Phase 2 runs replayed in worktrees at their own tags: same implementation, same result fingerprint, citable, same control acceptance as the primary runs (E15 FAILED on exactly rows 1 and 12). Overall: PASS. Report phase2_reproduction_2026-12-19_primary-account_7fc69b22.md; runs in evidence/primary-account-phase2/. This is a dry run of the tool, not the clean-account reproduction; the clean-account run follows.

## Phase 2 clean-account reproduction PASSED (December 19, 2026, 10:14 PM EST)

tools/reproduce_phase2.py in macOS account matlab-clean, fresh clone of /Users/Shared/mat-lab-phase2.bundle at HEAD dde616f, venv inside the repository, Python 3.14.11. Environment verification VERIFIED (not the primary user; repository in this user's home; fresh clone from the shared bundle; no inherited PYTHONPATH; only required packages; no policy signing keys; working tree clean). Suite at HEAD 418 passed, 3 xfailed. All ten Phase 2 runs replayed, each in a worktree at its own tag, each with runner exit 0, same implementation, same result fingerprint, citable and the same control acceptance as its primary run:
E06 e06_2026-12-19_c1d7ccd7; E11 e11_2026-12-19_3890e338; E12 e12_2026-12-19_00ccd6d1; E07 e07_2026-12-19_2cf54731 (real threads); E09 e09_2026-12-19_f99710d8; E16 e16_2026-12-19_14c32d63; E15 e15_2026-12-19_96839395 (control acceptance FAILED on exactly rows 1 and 12, as primary); E13 e13_2026-12-19_18657004; E14 e14_2026-12-19_0b3da47e; E10 e10_2026-12-19_d621331e. Overall: PASS.

Evidence label for these runs: "reproduced by the author from a tagged commit in a clean environment" (never "independently reproduced"). With this, ENG-01, 06, 07, 10, 11, 12, 13, 14, 15, 16 close as implemented, tested and reproduced in the lab; ENG-02, 03, 04 remain open as unresolved control failures E15-F01 to F03. Production validation, IP clearance (G01) and publication remain separate and on HOLD.

## PC-03 applied: Phase 2 evidence reconciliation (December 19, 2026)

Author decisions (10:30 PM EST): D1 A (main-text disclosure of the E14 result in Chapter 11), D2 C (Chapter 7 check 15 removed; reporting criterion recorded in the acceptance register, a deliberate relaxation), D3 A (status updates as a block). Manuscript v1.3.4 (310 pages provisional); chapters Ch2 1.0.5, Ch3 1.0.5, Ch6 1.0.4, Ch7 1.0.6, Ch8 1.0.5, Ch9 1.0.4, Ch10 1.0.5, Ch11 1.0.4, Ch12 1.0.6. Results sections appended to docs/specs/E06, E07, E09 to E16 (specification text unchanged). Companion page draft updated with recorded results. Remaining open in the lab: ENG-02, 03, 04 (E15-F01 to F03); F-E15-02 housekeeping; cosmetic E03 report label and reproduce_sprint1 footer. Publication HOLD unchanged.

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

## IC-04 run citable (December 19, 2026, 11:38 PM EST)

Run e11s-ic04_2026-12-19_a28d0380, tag v0.1.0-dev22-ic04 (commit 94e96af), clean tree. 19 of 19 controls PASS (IC-04 cases 1a to 3c and every_case; regression checks IC04-A to G, I, J); control acceptance PASSED; integrity: each experiment identical on rerun, compared before merging (IC04-H fix). results_sha256 11e10315eb55, regression_sha256 1b766a02d972. Suite before commit: 440 passed, 3 xfailed; tools/compare_head.py: all twelve recorded results unchanged at HEAD. Evidence commit 98d409a, pushed. Clean-account reproduction next (tools/reproduce_ic04.py).

## IC-04 CLOSED: clean-account reproduction PASSED (December 19, 2026, 11:43 PM EST)

tools/reproduce_ic04.py in account matlab-clean, fresh clone of /Users/Shared/mat-lab-ic04.bundle at HEAD 91f4a33, environment VERIFIED. Suite at HEAD 440 passed, 3 xfailed. Run e11s-ic04_2026-12-19_a28d0380 replayed at tag v0.1.0-dev22-ic04 as e11s-ic04_2026-12-19_78a369e2: same implementation, same original and regression result fingerprints, citable, control acceptance PASSED. Overall: PASS. Evidence class: reproduced by the author from a tagged commit in a clean environment.

IC-04 closed: findings F-IC04-01 to F-IC04-10 fixed and recorded; initial failures (6 of 10; addendum 0 of 5; addendum 2, 0 of 2) preserved in this tracker. Open for the manuscript (one sentence, authorized earlier): Chapter 3 Note 4 to report the supplementary result. Next milestone: MAT Negotiation Laboratory v1.0 Release Candidate.

Note (December 19, 2026, 11:46 PM EST): after the clean-account run, commands left over from an earlier paste ran again in the primary account (uchak), in ~/mat-lab-ic04. That run (e11s-ic04_2026-12-19_53762e33) matched the results, but tools/reproduce_ic04.py correctly reported environment NOT VERIFIED (primary user; signing keys present) and Overall: FAIL. It is not clean-account evidence and is not filed. The clean-account evidence is run e11s-ic04_2026-12-19_78a369e2, copied to /Users/Shared before exit. The environment check worked as designed.

## E12 correction: five defects in the committed record module (December 20, 2026, 11:20 AM EST)

Source: a review of the committed src/matlab/ledger.py (commit 696bf7d) in a separate conversation ("MAT Negotiation Lab Phase 2 Sprint 9"). That conversation's own files diverged from the repository and are not used; the repository is the source of truth. Each finding was confirmed against the committed code, then docs/specs/E12_correction.md was frozen. Against 696bf7d's ledger.py: 0 of 5 checks pass.
- F-E12-01 (material): anchors were a list on the record object, so the record's keepers could rewrite the chain and the anchor together and verification passed. The spec and Chapter 8 require anchors the keepers cannot change. Fixed: separate append-only AnchorArchive returning copies.
- F-E12-02: the unanchored count used sequence numbers and was wrong after a gap in the anchored stretch (1 reported, 2 actual). Fixed: counts entries.
- F-E12-03: replay of a decision with no recorded build raised KeyError. Fixed: NOT_REPLAYABLE.
- F-E12-04: anchoring an empty record raised IndexError. Fixed: clear ValueError, nothing written.
- F-E12-05 and F-E12-06: the counterparty view carried message_id, which the spec does not list, and E12-13 checked against the code's own field list. Fixed: type, terms and edge_time only; E12-13 now checks the spec's fields. E12-16 now simulates a missing archive and a failed anchor through the archive.

After the fix (cloud): checks 5 of 5; E12 19 of 19 (cloud results fingerprint a2d309f0b1ec; whether it matches the recorded run is settled by tools/compare_head.py on the Mac); E09, E07, E13, E10 unchanged. The recorded E12 run e12_2026-12-19_c86fbea9 and its reproduction stand as the record of the defective code. New runner tools/run_e12c.py records E12 with the correction checks (separate fingerprints, compared before merging); new general tools/reproduce_run.py. Chapter 8 Note 4 to be corrected after the clean-account reproduction.

F-REP-05 (December 20, 2026, tool defect): the first clean-account run of tools/reproduce_run.py (report reproduction_e12c_2026-12-20_clean-account, Overall FAIL) could not read the pytest summary line ("no summary line") and wrote literal \n into its report, because the file was written with doubled backslashes in its regular expression and join strings. The experiment comparison in the same report passed (e12c_2026-12-20_61a48343: same implementation, same results_sha256 and correction_sha256, citable, PASSED). Fixed; the FAIL report is kept as evidence and the reproduction is rerun from a new tag. Not a difference in results.

E12 correction closed (December 20, 2026): reproduction attempt 2 Overall PASS, run e12c_2026-12-20_c9daac75, commit 7985f9b. ENG-10 and ENG-11 remain closed on the corrected run. Manuscript PC-05 (v1.3.9) corrects Chapter 8 Note 4.

## Phase 2 planted-defect audit (December 20, 2026, 12:10 PM EST)

Author decision: audit all six Phase 2 modules built before IC-04. Spec docs/specs/AUDIT_phase2_planted_defects.md frozen before planting; results docs/audit_phase2_results_v1.0.md. 107 rows against HEAD 7985f9b (cloud copy only): 82 caught, 7 caught only by an unrelated error (F-AUD-06), 17 survived, 1 not planted (X02, race, to run on the Mac). Survivors: 11 test gaps, 3 equivalent, 1 code defect, 1 both.
Code defects, open: F-AUD-01 (E07 holdings not reconciled to published value), F-AUD-02 (E13 checkpoint signatures ignore revocation), F-AUD-03 (E14 approved summary trusted by its label), F-AUD-04 (E10 release matching does not bind security, side or counterparty; material; extends F-E10-01), F-AUD-05 (E10 arrived_unbooked always empty). Manuscript dependence: Ch12 Note (F-E10-01 reported as fixed), Ch11 E14 Note ("people are held to the same information rules"). Each to be handled like E12: frozen check, fails before, passes after, compare_head, new citable runs and clean-account reproduction where results or claims change, then manuscript corrections.

## Audit correction (December 20, 2026, 12:30 PM EST)

Spec docs/specs/AUDIT_correction.md frozen before the fix (amendment 1 recorded: E13-15 field set gains the signing time). Checks A1 to A5 failed 0 of 5 against 7985f9b. Fixed: F-AUD-01 holdings reconciled to the published value (E07 fixture gains values); F-AUD-02 checkpoint signing time signed and verified at that time; F-AUD-03 approved summary checked by structure; F-AUD-04 release binds instrument (security register), side and counterparty to the matched record (E10 world registers XYZ); F-AUD-05 arrived_unbooked reads the acceptance's offer. After the fix (cloud): A1 to A5 pass; E07 25/25, E09 22/22, E16 17/17, E13 17/17, E14 4/4, E10 14/14, every results fingerprint unchanged; planted rows rerun, no catch lost. Runner tools/run_auditc.py; tests/test_audit_correction.py. Open: 11 test gaps, 7 error-only catches (F-AUD-06), race X02 on the Mac.

Audit test gaps closed (December 20, 2026, 12:45 PM EST): experiments/audit_tests.py, 18 checks (11 test gaps, 7 error-only catches, F-AUD-06), all pass on the corrected code; each fails against its own planted defect and no other (19 plants). tests/test_audit_tests.py; included in tools/run_auditc.py. tools/audit_race.py plants X02 on the Mac (not yet run). Expected suite: 470 passed, 3 xfailed (446 earlier, plus 5 correction checks, 18 audit rows and 1 completeness test; 469 stated earlier was a counting error).

X02 (race) run on the Mac, December 20, 2026, 12:47 PM EST: tools/audit_race.py, E07 against the committed module 25 of 25; against the planted module (locks removed) E07-01 and E07-02 fail. X02 CAUGHT. Every planted row now has a result.

Audit correction closed (December 20, 2026): clean-account reproduction auditc_2026-12-20_c7b425b9 Overall PASS, suite 470 passed and 3 xfailed, commit 25f3451. F-AUD-01 to 06 closed. Manuscript PC-06 (v1.3.10) corrects the Chapter 11 E14 Note and the Chapter 12 E10 Note.

## Requirement closure record (December 20, 2026, author decision)

Closed on recorded, reproduced runs, before tag v1.0.0-rc1:
- ENG-05: E15 timing row, e15_2026-12-19_7e517253 (reproduced e15_2026-12-19_96839395)
- ENG-08: E16-09, 11, 12, 15, e16_2026-12-19_6c6d548a; AUDITC A4, auditc_2026-12-20_4cc6af9f
- ENG-09: E16-15, e16_2026-12-19_6c6d548a; AUDITC A4 and I11, auditc_2026-12-20_4cc6af9f
- ENG-17: E10, e10_2026-12-19_f94db62f (reproduced e10_2026-12-19_d621331e); AUDITC, auditc_2026-12-20_c7b425b9
- ENG-18: E01, e01_2026-12-19_3d14ebc9 (reproduced e01_2026-12-19_dd1e5940)
- ENG-19: E05p e05p_2026-12-19_347456d7, E06 e06_2026-12-19_0f6c13a4, E10, E12C e12c_2026-12-20_6b0a2e4b, E15 replay rule (2,140 requests)

Already closed in earlier entries and now marked in the table: ENG-01, 06, 07 (Phase 2 reproduction), ENG-10, 11 (corrected run E12C), ENG-12 to 16 (Phase 2 reproduction; ENG-16 as corrected by F-AUD-03).
Still open: ENG-02 (reply headroom on real hardware), ENG-03 (leakage; E15-F01 to F03), ENG-04 (value per attempt).
