# Policy

The one authoritative institutional policy for every test and experiment (ENG-19, DEV-04).

| File | Content |
|---|---|
| `mat_policy_v1.toml` | Authority thresholds in cents, prohibited instruments, approval validity (D3), rejection budgets |
| `approver_registry.toml` | Named approvers, roles and public keys |
| `standing_authorizations.toml` | Standing authorization records for STANDING-tier trades |
| `*.toml.sig` | Ed25519 signature over each file's exact bytes |
| `keys/policy_signing_key.pub` | Public key the lab verifies against |

After any change: `python tools/sign_policy.py`, then commit. The lab refuses to start on a missing, altered or wrongly signed file. Private keys live in `~/.mat-lab-keys` and are never committed; back that folder up.
