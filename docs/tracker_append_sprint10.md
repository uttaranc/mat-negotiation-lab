
## Sprint 10: E07 concurrent negotiations and aggregate exposure (DEV-17), December 19, 2026

Spec docs/specs/E07_implementation.md v1.0 frozen before code (lab values: healthcare $150M limit, $40M start; single-name $80M; gross $2,000M; capital $160M at 8%; counterparty $60M at 10%; holdings older than 2 days unknown; 0.5% reconciliation; E07-13 allocations block, portfolio, fund $20M each, voice $10M, manual outage $10M, $5M held back for client orders). New: src/matlab/exposure.py (look-through for single, basket and fund; atomic reserve over every touched limit with per-limit locks in fixed order; identifier check inside the step; allocations plus shared pool, no lend or borrow; breach policy for reductions on breached limits, credit only on confirmation; lifecycle accept, partial, amend both or replace, expiry only on reconciled edge record via ledger.offer_state, effective withdrawal, uncertain transmission retained; release check owner, fingerprint, validity under limits in force, single use; versioned limit changes by named risk person only, breach history kept; market-driven breach alert; outage, manual outage book, recovery from durable journal with record repair), experiments/e07_exposure.py, tools/run_sprint10.py, tests/test_e07.py (26 tests).

Cloud check: 24 of 24 pass; healthcare afternoon under the rule matches Chapter 10 Note 1 in both orders ($149.5M arrival order with the fund refused; $142.5M fund first with the block refused); rerun identical. Fault injection: 20 deliberate defects in exposure.py, each caught by the expected test (one, rebuilding uncommitted intents, was missed at first; E07-21 tightened to check state after recovery and before retry, then caught).

Recorded limits and deviations:
- F-E07-01 (test environment): the cloud sandbox cannot start threads, so the cloud check ran the concurrent tests (E07-01, 02, 20) in sequence. Real-thread evidence for those three comes only from the Mac run. E07-02 burst reduced from 20 to 12 requests ($10M each against $110M; 11 fit) before any run.
- Atomicity of check and reserve under real threads is shown by outcomes (never more than the limit, exactly one of two), not by fault injection; a race mutant cannot be shown in the cloud.
- The service is not yet wired into the release desk's pre-release check; E07 exercises it directly. Wiring is with E10.
- Breach policy approval is a set of approved request ids, not a signed approval; the Chapter 2 approval store is not reused here.
- E07 cannot show that a firm has found every system that uses its limits (Chapter 10).
