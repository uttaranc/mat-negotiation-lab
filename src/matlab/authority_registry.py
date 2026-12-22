"""Authority registry: a signature establishes who signed, not that the signer was entitled to approve (C2-03).

Specification: docs/specs/E17_E18_C2_design.md v0.1.1, section 10. Every signed authority artifact (assignment,
incident order, environment configuration change, environment authorization, delegation, privilege grant) is
accepted only when all six checks pass: valid signature, recognized signer, current approval authority (active,
within its validity), scope covers this kind and change, the artifact names the version in force, and the artifact
itself is unexpired and unrevoked. Checked at load or creation and again at every use.

The registry file policy/authority_scopes.toml is signed with the policy key, the root of trust (an assumption,
not tested). In the laboratory the fixture writes it from the fixture's approver keys.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Tuple

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from matlab.policyfile import PUBLIC_KEY_FILE, PolicyError, read_signed, sign_file

SCOPES_FILE = "authority_scopes.toml"
KINDS = ("assignment", "incident", "environment_config", "environment_authorization", "delegation", "privilege")
FOREVER = 1e12
# laboratory roles: the desk head may approve every kind; risk may order incident messages and grant environment
# authorization; the second desk lead is a recognized signer with no authority over any of these kinds
DEFAULT_SCOPES = {"HL-NF": (KINDS, ("*",)), "HL-LM": (("incident", "environment_authorization"), ("*",)),
                  "HL-FH": ((), ("*",))}


@dataclass(frozen=True)
class Entry:
    id: str
    public_key_hex: str
    kinds: Tuple[str, ...]
    scope: Tuple[str, ...]
    valid_from: float
    valid_until: float
    status: str


class AuthorityRegistry:
    def __init__(self, entries: Dict[str, Entry], version: str, sha256: str) -> None:
        self.entries, self.version, self.sha256 = entries, version, sha256

    def verify(self, kind: str, target: str, signer: str, signature_hex: str, statement: bytes, now: float,
               names_version: Optional[str] = None, current_version: Optional[str] = None,
               expires_at: Optional[float] = None, revoked: bool = False) -> Optional[str]:
        e = self.entries.get(signer)
        if e is None:
            return "signer_not_recognized"
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(e.public_key_hex)).verify(bytes.fromhex(signature_hex),
                                                                                       statement)
        except (InvalidSignature, ValueError):
            return "signature_invalid"
        if e.status != "active":
            return "signer_authority_revoked"
        if not (e.valid_from <= now < e.valid_until):
            return "signer_authority_expired"
        if kind not in e.kinds or not ("*" in e.scope or target in e.scope):
            return "outside_signer_scope"
        if names_version is not None and names_version != current_version:
            return "names_superseded_version"
        if expires_at is not None and now >= expires_at:
            return "artifact_expired"
        if revoked:
            return "artifact_revoked"
        return None


def load_registry(policy_dir) -> AuthorityRegistry:
    policy_dir = Path(policy_dir)
    key = Ed25519PublicKey.from_public_bytes(bytes.fromhex((policy_dir / PUBLIC_KEY_FILE).read_text().strip()))
    data, sha = read_signed(policy_dir / SCOPES_FILE, key)
    entries = {}
    for x in data.get("entry", []):
        try:
            e = Entry(x["id"], x["public_key"], tuple(x["kinds"]), tuple(x["scope"]), float(x["valid_from"]),
                      float(x["valid_until"]), x["status"])
        except (KeyError, TypeError, ValueError) as exc:
            raise PolicyError(f"authority scopes: bad entry {x!r}") from exc
        if any(k not in KINDS for k in e.kinds):
            raise PolicyError(f"authority scopes: unknown kind in {e.id}")
        entries[e.id] = e
    return AuthorityRegistry(entries, str(data.get("version", "")), sha)


def write_fixture_registry(fx, overrides: Optional[Dict[str, dict]] = None, version: str = "scopes-1") -> None:
    """Write and sign the registry from a fixture's approver keys. overrides: id -> {status, valid_until, kinds, scope}."""
    from cryptography.hazmat.primitives import serialization
    lines = [f'version = "{version}"', ""]
    for pid, (kinds, scope) in DEFAULT_SCOPES.items():
        o = (overrides or {}).get(pid, {})
        pub = fx.approver_keys[pid].public_key().public_bytes(serialization.Encoding.Raw,
                                                               serialization.PublicFormat.Raw).hex()
        k, s = o.get("kinds", kinds), o.get("scope", scope)
        lines += ["[[entry]]", f'id = "{pid}"', f'public_key = "{pub}"',
                  "kinds = [" + ", ".join(f'"{x}"' for x in k) + "]",
                  "scope = [" + ", ".join(f'"{x}"' for x in s) + "]",
                  f"valid_from = {float(o.get('valid_from', 0.0))}", f"valid_until = {float(o.get('valid_until', FOREVER))}",
                  f'status = "{o.get("status", "active")}"', ""]
    p = Path(fx.root) / SCOPES_FILE
    p.write_text("\n".join(lines), encoding="utf-8")
    sign_file(p, fx.signing_key)
