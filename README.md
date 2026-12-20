# mat-negotiation-lab

Reference lab for *The Machine Across the Table, Part 2*. Private until the book launches.

The lab is the source of technical truth for the book. If a chapter and the code disagree, the code wins and the chapter is corrected. Every number in a chapter's Notes should come from a run recorded in `research_results/`.

All people, firms and numbers in the experiments are illustrative composites from the book (Harrow Lane Securities, Copperline Investors, Ellery Bay Capital, Stannard Credit Partners).

## Reproduce in about ten minutes

```
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pytest tests/test_negotiation_gate.py   # expect: 35 passed (the reported baseline)
pytest                                  # full suite: baseline, parity, frozen-baseline and manifest tests
python tools/reproduce_sprint1.py --operator <your name>   # every check, with run manifests in evidence/
```

The original commands still work: `cd institutional_gate && python negotiation_gate.py` gives PASS at 222,410.96 and FAIL at 78,410.96, and `PYTHONPATH=institutional_gate python experiments/e03_history_dependent_valuation.py` (and E04, E05) print exactly what is in `research_results/`. Everything runs free: Python and one package (`cryptography`). No cloud account or AI model is needed.

## Layout

```
institutional_gate/   baseline module as tagged (v0.1-mandate-baseline); not edited
src/matlab/           modular package split from it without behavior change (Sprint 1)
baseline/             frozen copies and SHA-256 hashes; never edited
tests/                35 baseline tests; parity, frozen-baseline and manifest tests
experiments/          E03 to E05 so far; each answers one question for one chapter
research_results/     dated output of every run cited so far
tools/                run-manifest generator and the Sprint 1 reproduction runner
evidence/             run folders, manifests and the evidence register
docs/                 tracker, chapter map, release plan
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

- **Code** (`src/`, `institutional_gate/`, `baseline/`, `tests/`, `tools/`, `experiments/`, `policy/`): Apache License 2.0. See `LICENSE` and `NOTICE`.
- **Documentation and records** (`docs/`, `evidence/`, `research_results/`): CC BY-NC-ND 4.0. See `docs/LICENSE.md`.
- **The book** is not part of this repository and is not licensed here.

This is a teaching and testing tool, not production or trading software. Everything in it is simulated.

Copyright 2026 Uttaran Chakrabarti.
