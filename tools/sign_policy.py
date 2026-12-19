"""Sign the policy files (DEV-04). Run after any change to policy/*.toml:

    python tools/sign_policy.py

Keys live outside the repository, in ~/.mat-lab-keys (or $MAT_LAB_KEYS):
policy_signing.pem signs the three files, and approvers/<id>.pem holds each
approver's key. The first run creates them and fills each GENERATE
placeholder in policy/approver_registry.toml with that approver's public key.
Writes policy/*.toml.sig and policy/keys/policy_signing_key.pub. Back up the
keys folder; never commit it.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from matlab.policyfile import FILES, PUBLIC_KEY_FILE, load_bundle, sign_file  # noqa: E402
from matlab.release_config import COMMITTEE_FILE, EXTRA_FILES, load_release_config  # noqa: E402

KEYS = Path(os.environ.get("MAT_LAB_KEYS", str(Path.home() / ".mat-lab-keys")))


def _key(path: Path):
    if path.exists():
        return serialization.load_pem_private_key(path.read_bytes(), password=None)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    key = Ed25519PrivateKey.generate()
    path.write_bytes(key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                       serialization.NoEncryption()))
    os.chmod(path, 0o600)
    return key


def _pub(key) -> str:
    return key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


def main() -> int:
    if KEYS.resolve().is_relative_to(ROOT.resolve()):
        print("Refusing: the keys folder must be outside the repository.")
        return 2
    pdir = ROOT / "policy"
    for keyed in ("approver_registry.toml", COMMITTEE_FILE):
        path = pdir / keyed
        text = path.read_text(encoding="utf-8")
        text = re.sub(r'public_key = "GENERATE:([A-Za-z0-9_-]+)"',
                      lambda m: f'public_key = "{_pub(_key(KEYS / "approvers" / (m.group(1) + ".pem")))}"', text)
        path.write_text(text, encoding="utf-8")
    signer = _key(KEYS / "policy_signing.pem")
    (pdir / PUBLIC_KEY_FILE).parent.mkdir(exist_ok=True)
    (pdir / PUBLIC_KEY_FILE).write_text(_pub(signer) + "\n", encoding="utf-8")
    for name in FILES + EXTRA_FILES:
        sign_file(pdir / name, signer)
    b = load_bundle(pdir)
    cfg, _ = load_release_config(pdir, b)
    print(f"Release policy {cfg.version}, message types {cfg.protocol_version}.")
    print(f"Signed {len(FILES) + len(EXTRA_FILES)} files with key {b.signing_key_id}. Policy {b.policy.version}, "
          f"sha256 {b.policy.sha256[:16]}..., {len(b.approvers)} approvers, {len(b.standing)} standing record(s).")
    print(f"Private keys: {KEYS} (outside the repository; back it up, never commit it)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
