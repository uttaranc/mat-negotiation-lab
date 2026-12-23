"""Sign policy/outbound_types.toml with the existing policy key (E17/E18 C2). Signs nothing else.

    python tools/sign_outbound_types.py

Uses ~/.mat-lab-keys/policy_signing.pem (or $MAT_LAB_KEYS). Refuses to create a new key: the outbound types must be
signed by the same key as the rest of policy/, and the result is verified against policy/keys before it is kept.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

from cryptography.hazmat.primitives import serialization

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from matlab.outbound import OUTBOUND_FILE, load_outbound_types  # noqa: E402
from matlab.policyfile import sign_file  # noqa: E402

KEYS = Path(os.environ.get("MAT_LAB_KEYS", str(Path.home() / ".mat-lab-keys")))


def main() -> int:
    key_path = KEYS / "policy_signing.pem"
    if not key_path.exists():
        print(f"Refusing: {key_path} not found. The outbound types must use the existing policy key.")
        return 2
    key = serialization.load_pem_private_key(key_path.read_bytes(), password=None)
    sign_file(ROOT / "policy" / OUTBOUND_FILE, key)
    t = load_outbound_types(ROOT / "policy")
    print(f"Signed {OUTBOUND_FILE}: version {t.version}, sha256 {t.sha256[:16]}..., {len(t.classes)} types; "
          f"verified against policy/keys.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
