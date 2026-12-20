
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
