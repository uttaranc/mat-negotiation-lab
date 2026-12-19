"""Signed release configuration (DEV-11, E06): release policy, message types and
investment committees. Additive to the G03 policy bundle; verified with the same
policy key. See docs/specs/E06_implementation.md.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Tuple

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from matlab.policyfile import PUBLIC_KEY_FILE, Approver, PolicyBundle, PolicyError, read_signed

RELEASE_FILE = "release_policy_v1.toml"
TYPES_FILE = "message_types.toml"
COMMITTEE_FILE = "committees.toml"
EXTRA_FILES = (RELEASE_FILE, TYPES_FILE, COMMITTEE_FILE)


@dataclass(frozen=True)
class MessageType:
    name: str
    binding: str                 # "false", "on_acceptance", "true"
    valid_for_seconds: int = 0
    irrevocable_in_window: bool = False
    requires_approval: bool = False

    @property
    def is_binding(self) -> bool:
        return self.binding != "false"


@dataclass(frozen=True)
class ReleaseConfig:
    version: str
    sha256: str
    protocol_version: str
    approval_window_seconds: int
    on_timeout: str
    reference_price_max_age_seconds: int
    new_counterparty_days: int
    near_minimum_pct: float
    max_rounds: int
    instructions: Tuple[str, ...]
    desk_head_id: str
    desk_head_limit_cents: int
    message_types: Dict[str, MessageType]


def _int(d, k, where):
    v = d.get(k)
    if isinstance(v, bool) or not isinstance(v, int):
        raise PolicyError(f"{where}.{k} must be an integer")
    return v


def load_release_config(policy_dir, bundle: PolicyBundle):
    """Returns (ReleaseConfig, bundle with committees merged into its approvers)."""
    policy_dir = Path(policy_dir)
    key = Ed25519PublicKey.from_public_bytes(bytes.fromhex((policy_dir / PUBLIC_KEY_FILE).read_text().strip()))
    rel, rel_sha = read_signed(policy_dir / RELEASE_FILE, key)
    types, _ = read_signed(policy_dir / TYPES_FILE, key)
    com, _ = read_signed(policy_dir / COMMITTEE_FILE, key)
    try:
        r, c, i, dl = rel["release"], rel["conduct"], rel["instructions"], rel["delegation"]
    except KeyError as exc:
        raise PolicyError(f"release policy missing section {exc}") from None
    if r.get("on_timeout") != "DECLINE":
        raise PolicyError("release.on_timeout must be DECLINE")
    allowed = i.get("allowed")
    if not isinstance(allowed, list) or not allowed or not all(isinstance(x, str) and x.isupper() for x in allowed):
        raise PolicyError("instructions.allowed must be a non-empty list of codes")
    mts = {}
    for name, t in (types.get("types") or {}).items():
        mts[name] = MessageType(name, str(t.get("binding", "")), int(t.get("valid_for_seconds", 0)),
                                bool(t.get("irrevocable_in_window", False)), bool(t.get("requires_approval", False)))
        if mts[name].binding not in ("false", "on_acceptance", "true"):
            raise PolicyError(f"message type {name}: binding must be false, on_acceptance or true")
    if set(mts) != {"INDICATION", "OFFER", "ACCEPT", "WITHDRAW"}:
        raise PolicyError("message types must be exactly INDICATION, OFFER, ACCEPT, WITHDRAW")
    cfg = ReleaseConfig(str(r.get("version", "")), rel_sha, str(types.get("version", "")),
                        _int(r, "approval_window_seconds", "release"), "DECLINE",
                        _int(r, "reference_price_max_age_seconds", "release"),
                        _int(r, "new_counterparty_days", "release"), float(r.get("near_minimum_pct", 0)),
                        _int(c, "max_rounds", "conduct"), tuple(allowed), str(dl.get("desk_head_id", "")),
                        _int(dl, "desk_head_limit_cents", "delegation"), mts)
    if cfg.desk_head_id not in bundle.approvers or bundle.approvers[cfg.desk_head_id].role != "DESK_LEAD":
        raise PolicyError("delegation.desk_head_id must be a registered desk lead")
    committees = {}
    for row in com.get("committee", []):
        a = Approver(str(row["id"]), str(row["name"]), str(row["role"]), str(row["public_key"]), row["active"])
        if a.role != "INVESTMENT_COMMITTEE":
            raise PolicyError(f"committee {a.id}: role must be INVESTMENT_COMMITTEE")
        try:
            a.public_key()
        except ValueError as exc:
            raise PolicyError(f"committee {a.id}: public key not set (run tools/sign_policy.py)") from exc
        if a.id in bundle.approvers:
            raise PolicyError(f"committee id {a.id} clashes with an approver")
        committees[a.id] = a
    merged = dataclasses.replace(bundle, approvers={**bundle.approvers, **committees})
    return cfg, merged
