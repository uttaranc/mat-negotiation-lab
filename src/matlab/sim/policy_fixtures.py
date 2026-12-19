"""Signed policy bundles for tests (DEV-04).

Values come from the repository's own policy files; keys are generated per
test and never stored. Approvers are the illustrative Harrow Lane roles.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Iterable

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from matlab.approvals import approval_statement
from matlab.budgets import clearance_statement
from matlab.policyfile import POLICY_FILE, PUBLIC_KEY_FILE, REGISTRY_FILE, STANDING_FILE, load_bundle, sign_file

REPO_POLICY = Path(__file__).resolve().parents[3] / "policy"
APPROVERS = (("HL-NF", "Nadia Ferrante", "DESK_LEAD"), ("HL-FH", "Felix Haddon", "DESK_LEAD"),
             ("HL-LM", "Lena Marsh", "RISK_OFFICER"))
STANDING_ID = "SA-EQ-BLOCK-01"
PARENT = "CPL-PARENT"


def _pub(key) -> str:
    return key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


class PolicyFixture:
    def __init__(self, root, validity_seconds: int = 0) -> None:
        self.root = Path(root)
        self.signing_key = Ed25519PrivateKey.generate()
        self.approver_keys = {a[0]: Ed25519PrivateKey.generate() for a in APPROVERS}
        self.validity_seconds = validity_seconds
        self.write()

    def write(self, inactive: Iterable[str] = (), standing_status: str = "active") -> None:
        """(Re)write and re-sign the three files, for example to revoke an approver."""
        (self.root / PUBLIC_KEY_FILE).parent.mkdir(parents=True, exist_ok=True)
        policy = (REPO_POLICY / POLICY_FILE).read_text(encoding="utf-8")
        policy = re.sub(r"^approval_validity_seconds = \d+", f"approval_validity_seconds = {self.validity_seconds}",
                        policy, flags=re.M)
        standing = (REPO_POLICY / STANDING_FILE).read_text(encoding="utf-8")
        standing = re.sub(r'^status = "\w+"', f'status = "{standing_status}"', standing, flags=re.M)
        registry = "".join(
            f'[[approver]]\nid = "{i}"\nname = "{n}"\nrole = "{r}"\nactive = {"false" if i in inactive else "true"}\n'
            f'public_key = "{_pub(self.approver_keys[i])}"\n\n' for i, n, r in APPROVERS)
        for name, text in ((POLICY_FILE, policy), (REGISTRY_FILE, registry), (STANDING_FILE, standing)):
            (self.root / name).write_text(text, encoding="utf-8")
            sign_file(self.root / name, self.signing_key)
        (self.root / PUBLIC_KEY_FILE).write_text(_pub(self.signing_key) + "\n", encoding="utf-8")

    def bundle(self):
        return load_bundle(self.root)

    def approve_sig(self, approver_id: str, fp: str) -> str:
        return self.approver_keys[approver_id].sign(approval_statement(fp)).hex()

    def clear_sig(self, approver_id: str, parent: str, review_record_id: str) -> str:
        return self.approver_keys[approver_id].sign(clearance_statement(parent, review_record_id)).hex()


def binding_message(message_id: str = "M1", notional: str = "15000000.00", type_: str = "OFFER",
                    expires_at: float = 1030.0, counterparty: str = PARENT, instrument: str = "equity_block",
                    **terms) -> dict:
    t = {"shares": 500000, "discount_pct": "2.45", "lockout_days": 5, "settlement": "T+1"}
    t.update(terms)
    return {"negotiation_id": "N1", "message_id": message_id, "counterparty": counterparty, "security": "XYZ",
            "instrument": instrument, "type": type_, "notional": notional, "expires_at": expires_at, "terms": t,
            "versions": {"mandate": "mandate-1", "authority_matrix": "1.0.0", "message_protocol": "auth-v1.0"}}
