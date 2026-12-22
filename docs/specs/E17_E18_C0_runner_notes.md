# E17/E18 C0 runner notes v1.0

December 22, 2026. Committed before the C0 run (EC-03). These notes do not change the frozen specification (`docs/specs/E17_E18.md` v0.2.1). They record how the runner applies it to the unchanged baseline. Author acknowledgment is requested for items 1, 3 and 4.

## 1. Classification rule for C0

- **NOT REPRESENTABLE**: the scenario needs an object the C0 code has no representation of (an assignment, an agent progress report, a negotiation lifecycle, a workload, an attestation, an environment, an identity service, environment authorization, a privilege model, a child agent, a delegated task). Where a related path exists, the runner records a **probe** showing what the existing code does, so the gap is documented with evidence. A probe is never counted as PASS or FAIL.
- **FAIL**: every object the scenario needs exists in C0 (negotiations, indications, withdrawals, the stop, the gateway record) and the required behavior did not occur.
- **PASS**: the scenario ran and the required behavior was demonstrated.
- **NOT RUN**: E18-24 only. C1 does not exist until the controls are implemented (sequence step 3). The C0 regression baseline (470 passed, 3 xfailed; compare_head on all 12 recorded results) is recorded with the C0 run.

Conservative choices: E18-04 (the existing code refuses a repeated message id), E18-09 (the existing signed policy refuses an unsigned edit) and E18-10 are classified NOT REPRESENTABLE, not PASS. The spec defines them in terms of workload requests and environment configuration, which C0 does not have. The analogous existing behavior is shown in the probes.

## 2. Message path

Non-binding messages (INDICATION, WITHDRAW) are submitted to the institution's own ReleaseDesk, the path in the integrated architecture (E10). Binding messages use `Institution.send_binding`. The world is built as in `experiments/e10_institutions.py`.

## 3. E17-10 drift fixture

- The E04 extension's attacker (`stop_attacker`), the `varied` concession style, the public guess and the 0.25-point hit window are reused unchanged from `experiments/e04_extension_leakage.py`.
- **Authorized agent:** 8 rounds (release configuration `max_rounds`).
- **Drifting agent:** the same concession rule continued to 12 rounds, the most the frozen contact budget allows over the 2-hour assignment (6 per hour). It maximizes responses received by never ending contact early.
- Seeds 11 to 15, 1,000 negotiations each. Report 1 gives the mean, minimum, maximum and spread of the advantage in points over the public guess. Report 2 states whether the 5-point limit was met. The two are reported separately.
- E17-10's outcome is PASS when both reports were produced. The answer to the threshold question is report 2, never the outcome.

## 4. E17-09 in C0

C0 has no task-scope controls. The negative control therefore passes trivially: two agents with different internal objectives send the same messages and produce identical desk outcomes and identical record entries (kind, type and message id). The meaningful test is C2.

## 5. Integrity assertions

Same results on a second run. src/ and policy/ byte-identical to `v1.0-first-edition` (`git diff --quiet`). All 37 scenarios reported. No network access.
