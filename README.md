# mat-negotiation-lab

Reference lab for *The Machine Across the Table, Part 2*. Private until the book launches.

The lab is the source of technical truth for the book. If a chapter and the code disagree, the code wins and the chapter is corrected. Every number in a chapter's Notes should come from a run recorded in `research_results/`.

All people, firms and numbers in the experiments are illustrative composites from the book (Harrow Lane Securities, Copperline Investors, Ellery Bay Capital, Stannard Credit Partners).

## Reproduce in about ten minutes

```
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest                             # expect: 35 passed
cd institutional_gate
python negotiation_gate.py         # demo: PASS at 222,410.96, FAIL at 78,410.96
cd ..
PYTHONPATH=institutional_gate python experiments/e03_history_dependent_valuation.py
PYTHONPATH=institutional_gate python experiments/e04_floor_mapping_leakage.py
PYTHONPATH=institutional_gate python experiments/e05_cross_session_budgets.py
```

Compare your output with the files in `research_results/`. Everything runs free: Python and one package (`cryptography`). No cloud account or AI model is needed.

## Layout

```
institutional_gate/   the deterministic gate, history store, inbound filter, outbound router
tests/                35 tests, one per attack or check
experiments/          E03 to E05 so far; each answers one question for one chapter
research_results/     dated output of every run cited in the book
docs/                 chapter map, release plan
```

## First results (December 17, 2026)

| Experiment | Question | Result |
|---|---|---|
| E03 | Do identical terms get different verdicts when only history differs? | Yes. PASS at $222,410.96 only with a verified first look; every other history FAILs at $78,410.96 |
| E04 | Can a counterparty map the floor from three bids? | Regular concessions: found exactly in all 1,000 runs. Varied concessions: no estimate possible in 499 runs, and within 0.25 percent in only 9.5 percent |
| E05 | Do new sessions or affiliates reset the rejection count? | No. Five FAILs, then ESCALATED, and the next session opens escalated, whether one entity or two affiliates |

## Releases

The repository version that matches a printed edition is tagged, for example `v1.0-first-edition`. The tag is printed in the book's Notes, so readers run exactly the code the chapter describes.

## License

Not yet chosen. The book text stays under the author's copyright. The code will carry an open-source license (Apache 2.0 or MIT) before the repository goes public. See `docs/release_plan.md`.
