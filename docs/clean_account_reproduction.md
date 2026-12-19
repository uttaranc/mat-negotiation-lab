# Clean-account reproduction (Amendment A1 to D4, G02)

The lab has no second person to reproduce results, so G02 uses a second, fresh macOS user account on the same Mac. Nothing runs on GitHub's machines and no one else gets access. This tests that the written steps work without your settings, files or installed packages. It does not make the results "independently reproduced".

## 1. In your usual account: commit, tag, run, export

```
cd "$HOME/Downloads/MAT Part 2 Builds/mat-negotiation-lab"
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest                                     # expect 88 passed
git add -A
git commit -m "Sprint 1: frozen baseline, modular package, manifests, parity"
git tag v0.1.0-dev1-sprint1
python tools/reproduce_sprint1.py --operator uchak --environment primary-account
git bundle create /Users/Shared/mat-lab-sprint1.bundle --all
```

`/Users/Shared` is readable by every account on the Mac. The bundle carries the full history and tags, so the clean account can verify the exact commit without GitHub.

## 2. Create the clean account

System Settings, Users & Groups, Add User. Choose Standard, name it `matlab-clean`. Do not sign it into iCloud, GitHub or anything else. Log out, then log in as `matlab-clean`.

## 3. In the clean account: clone the tag and run

```
cd ~
git clone /Users/Shared/mat-lab-sprint1.bundle mat-negotiation-lab
cd mat-negotiation-lab
git checkout v0.1.0-dev1-sprint1
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pytest                                     # expect 88 passed
python tools/reproduce_sprint1.py --operator uchak --environment clean-account
cp evidence/sprint1_reproduction_*_clean-account.md /Users/Shared/
cp -R evidence /Users/Shared/mat-lab-clean-evidence
```

If macOS asks to install command line developer tools when you run `git`, accept. If `python3 --version` differs from your usual account, that is fine; the manifest records it.

## 4. Back in your usual account: file the evidence

```
cd "$HOME/Downloads/MAT Part 2 Builds/mat-negotiation-lab"
mkdir -p evidence/clean-account
cp -R /Users/Shared/mat-lab-clean-evidence/* evidence/clean-account/
git add evidence && git commit -m "G02 evidence: primary and clean-account reproductions"
git push && git push --tags                # private repository; storage only, no runs on GitHub
```

## What closes G02

Both reports say `Overall: PASS`, from the same tag, with every run marked citable. Any difference between the two accounts is recorded as a finding in the tracker, not rerun away.

## How results are described afterwards

"Reproduced by the author from a tagged commit in a clean user account." Not "independently reproduced". A second-person reproduction remains optional at G07 (`--environment second-person`).
