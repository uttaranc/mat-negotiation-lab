"""Signed release-configuration fixtures for E06 tests (DEV-11).

Extends PolicyFixture: also writes and signs release_policy_v1.toml, message_types.toml
and committees.toml, and can rewrite values to simulate an authority change.
"""
from __future__ import annotations

import re
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

from matlab.approvals import approval_statement
from matlab.policyfile import POLICY_FILE, sign_file
from matlab.release_config import COMMITTEE_FILE, EXTRA_FILES, RELEASE_FILE, load_release_config
from cryptography.hazmat.primitives import serialization

from matlab.sim.policy_fixtures import REPO_POLICY, PolicyFixture


def public_hex(key) -> str:
    return key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


class ReleaseFixture(PolicyFixture):
    def __init__(self, root, validity_seconds: int = 0) -> None:
        self.committee_keys = {"EB-IC": Ed25519PrivateKey.generate()}
        super().__init__(root, validity_seconds)

    def write(self, inactive=(), standing_status="active", standing_max_cents=None, desk_head_limit_cents=None,
              committee_active=True, desk_max_cents=None):
        super().write(inactive=inactive, standing_status=standing_status)
        if standing_max_cents is not None or desk_max_cents is not None:
            p = self.root / POLICY_FILE
            t = p.read_text(encoding="utf-8")
            if standing_max_cents is not None:
                t = re.sub(r"^standing_max_cents = [\d_]+", f"standing_max_cents = {standing_max_cents}", t, flags=re.M)
            if desk_max_cents is not None:
                t = re.sub(r"^desk_max_cents = [\d_]+", f"desk_max_cents = {desk_max_cents}", t, flags=re.M)
            p.write_text(t, encoding="utf-8")
            sign_file(p, self.signing_key)
        for name in EXTRA_FILES:
            t = (REPO_POLICY / name).read_text(encoding="utf-8")
            if name == COMMITTEE_FILE:
                # F-E06-02: replace whatever key the repository file holds (placeholder or the signed real key)
                t = re.sub(r'public_key = "[^"]*"', f'public_key = "{public_hex(self.committee_keys["EB-IC"])}"', t)
                if not committee_active:
                    t = t.replace("active = true", "active = false")
            if name == RELEASE_FILE and desk_head_limit_cents is not None:
                t = re.sub(r"^desk_head_limit_cents = [\d_]+", f"desk_head_limit_cents = {desk_head_limit_cents}", t, flags=re.M)
            (self.root / name).write_text(t, encoding="utf-8")
            sign_file(self.root / name, self.signing_key)

    def release_config(self):
        return load_release_config(self.root, self.bundle())

    def approve_sig(self, approver_id: str, fp: str) -> str:
        key = self.committee_keys.get(approver_id) or self.approver_keys[approver_id]
        return key.sign(approval_statement(fp)).hex()
