# Engineering tracker

Issues found during manuscript review that are deferred to code development. Each must be resolved, with a test, before the related chapter is accepted for publication.

| ID | Source | Issue | Resolution required | Status |
|---|---|---|---|---|
| ENG-01 | Ch 5 v0.2.1 First-Reading Test, Dec 18, 2026 | The reply scheduler sends through the Chapter 2 release function and then calls send() again | One authoritative transmission path: the release function is the only sender. Freshness checks (market data, authority, approval) run immediately before that single transmission | Open, E04 / E06 |
| ENG-02 | Ch 5 v0.2.1 FRT | The 0.35-second reply headroom is illustrative | Measure draft, revise and gate latency on target hardware; set the interval from the measured distribution; alert and count overruns | Open, E04-04, E04-09 |
| ENG-03 | Ch 5 v0.2.1 FRT | Leakage must be measured against a credible public-information baseline, including repeated negotiations | Implement the baseline and report floor accuracy, coverage, classification and learning separately | Open, E04-02, E04-03 |
| ENG-04 | Ch 5 v0.2.1 FRT | Profitability must be measured across all attempted negotiations, not only completed trades | Expected value per attempt: completion rate x margin, minus latency and review cost, at equal measured leak | Open, E04-08 |
| ENG-05 | Ch 5 drafting, Dec 18, 2026 (CH7-14) | Attack catalog timing row tests gate response time only | Add a test of reply time as the counterparty sees it, including internal revisions | Open, E15 |
| ENG-06 | Ch 3 v0.1 review (C03-04), Dec 18, 2026 | A list change takes up to 2 seconds to reach the gate; a release in that window could use stale eligibility | Release check reads the list service version inside the Chapter 2 atomic step and refuses if its copy is older or the service is unreachable; measure propagation time | Open, E11-06, E11-11, E11-13 |
| ENG-07 | Ch 3 v0.2 First-Reading Test (FRT3-02), Dec 18, 2026 | Checking the list version at release is necessary but not sufficient: a restriction could land between the version check and transmission. Related to the Chapter 2 release race (F02) and ENG-01 | Eligibility updates and commitment release share one lock: a list change waits for any release in progress, and a release waits for any change in progress. Single transmission path (ENG-01) | Open, E11-13, E06-13, E06-21 |
