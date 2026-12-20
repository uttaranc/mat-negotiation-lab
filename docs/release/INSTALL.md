# Install and reproduce, mat-negotiation-lab v1.0-first-edition

First edition release, tag `v1.0-first-edition`, the version described in *Building the Machine Across the Table*. Repository: https://github.com/uttaranc/mat-negotiation-lab. Code under Apache 2.0, documentation and records under CC BY-NC-ND 4.0 (see LICENSE, NOTICE and docs/LICENSE.md).

## Requirements

- Python 3.11 or later. Tested on Python 3.14.11 on macOS only; other versions and systems are untested. Check with `python3 --version`.
- Two packages: `cryptography>=42`, `pytest>=8`. No cloud account, network access or AI model is needed; runners refuse network access while they run.
- Git, to check out tags. About 1 MB of disk for the repository.

## Install

```
git clone https://github.com/uttaranc/mat-negotiation-lab.git
cd mat-negotiation-lab
git checkout v1.0-first-edition
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run the tests

```
pytest -q
```
On Windows, activate with `.venv\Scripts\activate` instead. Type each command on its own line; don't paste comments after a command.

Expected: **470 passed, 3 xfailed** (confirmed from a fresh clone of the GitHub repository on December 20, 2026). The three expected failures are the open controls E15-F01 to F03 and must show as xfailed, never passed.

## Reproduce a recorded run

Each run is reproduced from its own tag, because later work changed shared files. The tool checks out the tag in a separate worktree, runs it, and compares commit, input hashes, policy fingerprints and every results fingerprint with the recorded manifest:

```
python tools/reproduce_run.py --operator <name> --environment primary-account \
  --run e07_2026-12-19_1cc043b6 --tag v0.1.0-dev15-e07 --runner tools/run_sprint10.py --suite "470 passed"
```

Use the run, tag and runner from TEST_REPORT_v1.0.0-rc1.md. `--environment clean-account` adds checks that the account is fresh (no inherited PYTHONPATH, no signing keys, repository and virtual environment inside the account's home). The report is written to evidence/ and ends with Overall: PASS or FAIL.

To check that no recorded result changed at the current commit:

```
python tools/compare_head.py
```

## Signed policy

The policy files in policy/ are signed. Runs verify the signatures; they do not need the signing keys. Re-signing after a policy change needs keys in ~/.mat-lab-keys (tools/sign_policy.py); a changed policy changes every fingerprint and makes earlier runs non-comparable.

## What a pass means

A pass shows that the stated assertions held for scripted agents under the tested conditions. It does not validate any firm's systems or any AI model.
