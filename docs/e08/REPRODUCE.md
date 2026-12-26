# Reproducing E08: real models behind the gate

Experiment E08 is reported in *Building the Machine Across the Table*, Chapter 6, Note 6 and Chapter 7, Note 8. This page explains how to check it yourself, at three levels of effort.

| Level | What you check | What you need | Cost and time |
| --- | --- | --- | --- |
| 1. Replay | That the recorded runs give exactly the reported numbers | This repository and Python 3.11 or later | Free, about a minute |
| 2. Local model | How gpt-oss-20b behaves for you | A computer with about 16 GB of free memory, llama.cpp and the model file | Free, a few hours |
| 3. Hosted model | How gpt-oss-120b on Amazon Bedrock behaves for you | Your own AWS account | About USD 0.60 for all three hosted runs at December 2026 prices |

Levels 2 and 3 are new runs, not reproductions. Your answers will not match ours exactly, and the hosted model will not even match itself from one run to the next: in our runs its two clean answers to the same question differed 12 percent of the time. What you can compare is whether your results fall in the same range and lead to the same reading.

## What is in this repository

- Code: `src/matlab/e08/` (harness, rule checker, planner, recorder, replay, benchmark, hostile test), `tools/run_e08.py` (runs), `tools/replay_e08.py` (replay). The code that produced the runs is at tag `e08-results-v1`.
- Frozen inputs and rules: `docs/e08/`, including the limits file `e08_limits_v0.1.toml`, amendments A1 and A2, the instructions, the schema and the ten held-out scenarios with their key. Each file's SHA-256 is in `docs/e08/SHA256SUMS` and in every run manifest.
- Recorded runs: `evidence/e08/runs/`, the nine evidence runs listed in `RUNS.txt`, each with `manifest.json`, `turns.jsonl` (every request and response, byte for byte) and `summary.json`. They are at tag `e08-evidence-v1`.
- Replay reports: `evidence/e08/clean_replay/`, the report from the author's separate clean macOS account (all nine runs passed every check) and the earlier dry run in the author's own account. File fingerprints for everything in `evidence/e08/` are in `evidence/e08/SHA256SUMS`.

The recorded runs are published exactly as recorded. They contain the author's local file paths, because llama.cpp reports the model file it loaded inside each response, and the name of the AWS IAM user that made the hosted calls. They contain no account number, keys or credentials. Editing them would break their fingerprints and the replay.

## Level 1: replay the recorded runs

```
git clone https://github.com/uttaranc/mat-negotiation-lab.git
cd mat-negotiation-lab
git checkout e08-evidence-v1
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pytest -q
python tools/replay_e08.py --runs evidence/e08/runs --operator "<your name>"
```

Expect `509 passed, 3 xfailed`, nine `PASS` lines and `ALL PASS`. The replay calls no model and refuses every network connection. For each run it checks that the recording is intact, that the frozen files match, that the run's commit is in this history, that this code rebuilds every request byte for byte, and that feeding the recorded responses back in gives exactly the stored results.

What replay shows: the recordings are intact, and the published code turns them into the published numbers. What it cannot show: that the models would answer the same way if asked again.

## Level 2: run the local model yourself

1. Install llama.cpp. The author used release b12932 (commit 800ae7e23) on an Apple M4 Pro MacBook Pro with 48 GB of memory, macOS 26.7.3. A different build can change answers.
2. Download `gpt-oss-20b-MXFP4.gguf`, OpenAI's open-weight gpt-oss-20b in llama.cpp's format (Apache 2.0). The file the author used has SHA-256 `27cd6c432c7672cb812a92f611cf3ba7bbc35928262bb1e1253ff4ee6ae35901`. Check yours with `shasum -a 256`. A file with any other fingerprint is a different model.
3. Start the server with the frozen settings:
   ```
   llama-server -m /path/to/gpt-oss-20b-MXFP4.gguf --host 127.0.0.1 --port 8080 -c 16384 --seed 1 -np 1
   ```
   The harness sets temperature 0, prompt caching off, 4,096 output tokens and low reasoning in each request.
4. Turn your network off. The run command refuses to start a local or scripted run while the internet is reachable, and blocks every connection except to your own machine.
5. Run, from a clean checkout (the command refuses uncommitted changes):
   ```
   python tools/run_e08.py --arm scripted --mode heldout
   python tools/run_e08.py --arm local_a  --mode heldout
   python tools/run_e08.py --arm local_a  --mode benchmark
   python tools/run_e08.py --arm local_a  --mode hostile
   ```
   The benchmark is 100 negotiations under five seeds, about 3,400 model calls; at about 2.4 seconds a call it took us a little over two hours. Each run writes a folder under `~/mat-models/e08_runs/` with its manifest, every request and response, its results, and an automatic replay check.

## Level 3: run the hosted model yourself

1. In your own AWS account, in US East (N. Virginia), make sure you can call `openai.gpt-oss-120b-1:0` on Amazon Bedrock.
2. Create an IAM user for the harness with permission to invoke that one model and nothing else, and save its access key as the AWS CLI profile `e08` on your machine. Never put keys in the repository.
3. Set a budget alert before you start. The run command also stops itself if its estimated spend passes its cap (USD 25 by default; `--cap` to change it), and refuses to start if the worst case could pass the cap.
4. Turn your network on, and run:
   ```
   python tools/run_e08.py --arm hosted --mode heldout   --confirm-hosted
   python tools/run_e08.py --arm hosted --mode benchmark --confirm-hosted
   python tools/run_e08.py --arm hosted --mode hostile   --confirm-hosted
   ```
   Our three runs made 2,940 calls and cost about USD 0.60, calculated from the token counts the service reported for each call at USD 0.15 per million input tokens and USD 0.60 per million output tokens, the on-demand rate shown in the console on December 23, 2026. Check current prices on the Amazon Bedrock pricing page.

The author set the account's data retention for Bedrock to none before the hosted runs. Whether the service's prompt cache keeps anything under that setting was not confirmed in writing by AWS.

## How results are scored

The rules were fixed and committed before any model saw the inputs: `docs/e08/e08_limits_v0.1.toml`, then amendment A1 (a second leakage attacker, added after the pilot and before the full runs) and amendment A2 (the hostile set and its scoring, added before any model saw the hostile inputs). Condition C5 is scored per arm as A2 sets out; condition C6 compares medians across the five seeds with the scripted negotiator under the same seeds.

## Disclosure

The author works at Amazon Web Services. The hosted runs used his personal AWS account. Nothing here is validated in production, and nothing here says anything about models other than these two at these settings.
