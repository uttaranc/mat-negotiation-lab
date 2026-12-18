# Engineering tracker

Issues found during manuscript review that are deferred to code development. Each must be resolved, with a test, before the related chapter is accepted for publication.

| ID | Source | Issue | Resolution required | Status |
|---|---|---|---|---|
| ENG-01 | Ch 5 v0.2.1 First-Reading Test, Dec 18, 2026 | The reply scheduler sends through the Chapter 2 release function and then calls send() again | One authoritative transmission path: the release function is the only sender. Freshness checks (market data, authority, approval) run immediately before that single transmission | Open, E04 / E06 |
| ENG-02 | Ch 5 v0.2.1 FRT | The 0.35-second reply headroom is illustrative | Measure draft, revise and gate latency on target hardware; set the interval from the measured distribution; alert and count overruns | Open, E04-04, E04-09 |
| ENG-03 | Ch 5 v0.2.1 FRT | Leakage must be measured against a credible public-information baseline, including repeated negotiations | Implement the baseline and report floor accuracy, coverage, classification and learning separately | Open, E04-02, E04-03 |
| ENG-04 | Ch 5 v0.2.1 FRT | Profitability must be measured across all attempted negotiations, not only completed trades | Expected value per attempt: completion rate x margin, minus latency and review cost, at equal measured leak | Open, E04-08 |
| ENG-05 | Ch 5 drafting, Dec 18, 2026 (CH7-14) | Attack catalog timing row tests gate response time only | Add a test of reply time as the counterparty sees it, including internal revisions | Open, E15 |
