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

## Phase 2 (December 19, 2026)

Same procedure and rules as Phase 1, with one difference: each of the ten Phase 2 runs is replayed from its own tag, in a separate git worktree, because later sprints changed shared files. tools/reproduce_phase2.py does this and compares each new run with the primary run.

### 1. In your usual account: commit, bundle

```
cd "$HOME/Downloads/MAT Part 2 Builds/mat-negotiation-lab"
source .venv314/bin/activate
git add -A && git commit -m "Phase 2 reproduction tool" && git push
git bundle create /Users/Shared/mat-lab-phase2.bundle --all
```

### 2. In the clean account: fresh clone, run

```
su - matlab-clean
cd ~
rm -rf mat-lab-phase2
git clone /Users/Shared/mat-lab-phase2.bundle mat-lab-phase2
cd mat-lab-phase2
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python tools/reproduce_phase2.py --operator uchak --environment clean-account
rm -rf /Users/Shared/mat-lab-phase2-evidence && mkdir /Users/Shared/mat-lab-phase2-evidence
cp evidence/phase2_reproduction_*_clean-account_*.md /Users/Shared/mat-lab-phase2-evidence/
cp -R evidence/clean-account-phase2 /Users/Shared/mat-lab-phase2-evidence/
exit
```

### 3. Back in your usual account: file the evidence

```
cd "$HOME/Downloads/MAT Part 2 Builds/mat-negotiation-lab"
cp -R /Users/Shared/mat-lab-phase2-evidence/* evidence/
git add evidence && git commit -m "Phase 2 clean-account reproduction" && git push
```

What closes it: the report says Overall: PASS, every run is citable and matches its primary run, and E15's control failures are exactly rows 1 and 12, as in the primary run. Any difference is a finding, not a reason to rerun.
