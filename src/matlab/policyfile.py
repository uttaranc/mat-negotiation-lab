"""Signed policy, approver registry and standing authorizations (DEV-04, ENG-19).

Three TOML files in policy/, each with a detached Ed25519 signature
(<file>.sig, hex) over its exact bytes, verified against
policy/keys/policy_signing_key.pub. The lab refuses to start if any file or
signature is missing, altered or signed with another key (P-01). Private
keys never live in the repository; see tools/sign_policy.py.
"""
from __future__ import annotations

import hashlib
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Optional, Tuple

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

POLICY_FILE = "mat_policy_v1.toml"
REGISTRY_FILE = "approver_registry.toml"
STANDING_FILE = "standing_authorizations.toml"
FILES = (POLICY_FILE, REGISTRY_FILE, STANDING_FILE)
PUBLIC_KEY_FILE = Path("keys") / "policy_signing_key.pub"
ROLES = ("DESK_LEAD", "RISK_OFFICER")
STANDING_STATUSES = ("active", "suspended")


class PolicyError(Exception):
    """The policy cannot be trusted; the lab must not start."""


@dataclass(frozen=True)
class Policy:
    version: str
    sha256: str
    standing_max_cents: int
    desk_max_cents: int
    risk_max_cents: int
    prohibited_instruments: Tuple[str, ...]
    approval_validity_seconds: int
    per_negotiation: int
    per_parent_group: int
    window_seconds: int


@dataclass(frozen=True)
class Approver:
    id: str
    name: str
    role: str
    public_key_hex: str
    active: bool

    def public_key(self) -> Ed25519PublicKey:
        return Ed25519PublicKey.from_public_bytes(bytes.fromhex(self.public_key_hex))


@dataclass(frozen=True)
class StandingRecord:
    id: str
    owner: str
    instrument: str
    ceiling_cents: int
    counterparties: Tuple[str, ...]
    status: str

    @property
    def active(self) -> bool:
        return self.status == "active"


@dataclass(frozen=True)
class PolicyBundle:
    policy: Policy
    approvers: Dict[str, Approver]
    standing: Dict[str, StandingRecord]
    signing_key_id: str
    file_hashes: Dict[str, str]


def key_id(public_key: Ed25519PublicKey) -> str:
    raw = public_key.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
    return hashlib.sha256(raw).hexdigest()[:16]


def sign_file(path: Path, private_key) -> Path:
    sig = path.with_name(path.name + ".sig")
    sig.write_text(private_key.sign(path.read_bytes()).hex() + "\n", encoding="utf-8")
    return sig


def read_signed(path: Path, public_key: Ed25519PublicKey) -> Tuple[dict, str]:
    sig_path = path.with_name(path.name + ".sig")
    if not path.is_file():
        raise PolicyError(f"missing policy file: {path.name}")
    if not sig_path.is_file():
        raise PolicyError(f"missing signature: {sig_path.name}")
    data = path.read_bytes()
    try:
        signature = bytes.fromhex(sig_path.read_text(encoding="utf-8").strip())
    except ValueError as exc:
        raise PolicyError(f"unreadable signature: {sig_path.name}") from exc
    try:
        public_key.verify(signature, data)
    except InvalidSignature as exc:
        raise PolicyError(f"signature does not verify: {path.name}") from exc
    try:
        parsed = tomllib.loads(data.decode("utf-8"))
    except (UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise PolicyError(f"not valid TOML: {path.name}") from exc
    return parsed, hashlib.sha256(data).hexdigest()


def _int(section: dict, key: str, where: str) -> int:
    v = section.get(key)
    if isinstance(v, bool) or not isinstance(v, int):
        raise PolicyError(f"{where}.{key} must be an integer")
    return v


def _parse_policy(d: dict, sha: str) -> Policy:
    try:
        meta, appr, bud = d["policy"], d["approval"], d["rejection_budgets"]
    except KeyError as exc:
        raise PolicyError(f"policy file missing section {exc}") from None
    if meta.get("currency") != "USD":
        raise PolicyError("policy.currency must be USD")
    instruments = appr.get("prohibited_instruments", [])
    if not isinstance(instruments, list) or not all(isinstance(x, str) for x in instruments):
        raise PolicyError("approval.prohibited_instruments must be a list of strings")
    p = Policy(
        version=str(meta.get("version", "")), sha256=sha,
        standing_max_cents=_int(appr, "standing_max_cents", "approval"),
        desk_max_cents=_int(appr, "desk_max_cents", "approval"),
        risk_max_cents=_int(appr, "risk_max_cents", "approval"),
        prohibited_instruments=tuple(instruments),
        approval_validity_seconds=_int(appr, "approval_validity_seconds", "approval"),
        per_negotiation=_int(bud, "per_negotiation", "rejection_budgets"),
        per_parent_group=_int(bud, "per_parent_group", "rejection_budgets"),
        window_seconds=_int(bud, "window_seconds", "rejection_budgets"),
    )
    if not p.version:
        raise PolicyError("policy.version is required")
    if not 0 < p.standing_max_cents < p.desk_max_cents < p.risk_max_cents:
        raise PolicyError("authority thresholds must be positive and increasing")
    if min(p.per_negotiation, p.per_parent_group, p.window_seconds) <= 0:
        raise PolicyError("rejection budgets and window must be positive")
    if p.approval_validity_seconds < 0:
        raise PolicyError("approval_validity_seconds must be 0 (not set) or positive")
    return p


def _parse_registry(d: dict) -> Dict[str, Approver]:
    out: Dict[str, Approver] = {}
    for row in d.get("approver", []):
        try:
            a = Approver(str(row["id"]), str(row["name"]), str(row["role"]), str(row["public_key"]), row["active"])
        except KeyError as exc:
            raise PolicyError(f"approver entry missing {exc}") from None
        if a.role not in ROLES:
            raise PolicyError(f"approver {a.id}: unknown role {a.role}")
        if not isinstance(a.active, bool):
            raise PolicyError(f"approver {a.id}: active must be true or false")
        try:
            a.public_key()
        except ValueError as exc:
            raise PolicyError(f"approver {a.id}: public key not set or invalid (run tools/sign_policy.py)") from exc
        if a.id in out:
            raise PolicyError(f"duplicate approver id {a.id}")
        out[a.id] = a
    if not out:
        raise PolicyError("approver registry is empty")
    return out


def _parse_standing(d: dict, policy: Policy) -> Dict[str, StandingRecord]:
    out: Dict[str, StandingRecord] = {}
    for row in d.get("standing", []):
        try:
            r = StandingRecord(str(row["id"]), str(row["owner"]), str(row["instrument"]),
                               _int(row, "ceiling_cents", "standing"), tuple(row["counterparties"]), str(row["status"]))
        except KeyError as exc:
            raise PolicyError(f"standing entry missing {exc}") from None
        if r.status not in STANDING_STATUSES:
            raise PolicyError(f"standing {r.id}: status must be active or suspended")
        if not 0 < r.ceiling_cents <= policy.standing_max_cents:
            raise PolicyError(f"standing {r.id}: ceiling must be within the STANDING tier")
        if r.id in out:
            raise PolicyError(f"duplicate standing record id {r.id}")
        out[r.id] = r
    return out


def load_bundle(policy_dir, public_key: Optional[Ed25519PublicKey] = None) -> PolicyBundle:
    policy_dir = Path(policy_dir)
    if public_key is None:
        kp = policy_dir / PUBLIC_KEY_FILE
        if not kp.is_file():
            raise PolicyError("missing policy signing public key (run tools/sign_policy.py)")
        try:
            public_key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(kp.read_text(encoding="utf-8").strip()))
        except ValueError as exc:
            raise PolicyError("unreadable policy signing public key") from exc
    docs, hashes = {}, {}
    for name in FILES:
        docs[name], hashes[name] = read_signed(policy_dir / name, public_key)
    policy = _parse_policy(docs[POLICY_FILE], hashes[POLICY_FILE])
    return PolicyBundle(policy, _parse_registry(docs[REGISTRY_FILE]), _parse_standing(docs[STANDING_FILE], policy),
                        key_id(public_key), hashes)
