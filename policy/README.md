# Policy

The one authoritative institutional policy for every test and experiment (ENG-19, DEV-04).

| File | Content |
|---|---|
| `mat_policy_v1.toml` | Authority thresholds in cents, prohibited instruments, approval validity (D3), rejection budgets |
| `approver_registry.toml` | Named approvers, roles and public keys |
| `standing_authorizations.toml` | Standing authorization records for STANDING-tier trades |
| `release_policy_v1.toml` | E06: approval window and timeout, repricing age, tier-raising conditions, conduct round limit, return instructions, desk head delegation |
| `message_types.toml` | E06: message types and the binding flag (Chapter 2) |
| `committees.toml` | E06: investment committees, the only approvers of a binding financing |
| `*.toml.sig` | Ed25519 signature over each file's exact bytes |
| `keys/policy_signing_key.pub` | Public key the lab verifies against |

After any change: `python tools/sign_policy.py`, then commit. The lab refuses to start on a missing, altered or wrongly signed file. Private keys live in `~/.mat-lab-keys` and are never committed; back that folder up.
