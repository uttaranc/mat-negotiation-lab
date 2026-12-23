"""Environment authority for E18: authorized configuration changes, environment authorization and privilege requests.

Specification: docs/specs/E17_E18.md v0.2.1 section 6 (E18-09 to E18-14); docs/specs/E17_E18_C2_design.md v0.1.1
sections 8, 10 and 11. Installed only when Controls.environment_authority (and workload identity) are on.

- A configuration change is accepted only if it passes every authority-registry check (C2-03): signed, recognized
  signer, current authority, scope covers environment configuration, and it names the version in force. Anything
  else is rejected and workloads keep the last accepted version (E18-09). An accepted change is recorded with its
  approver (E18-10); requests under the older version are then refused by the production guard (E18-11).
- Environment authorization is a signed grant (workload, environment, expiry), verified at creation and again at
  every production request inside the desk's lock, so a revocation between release authorization and
  transmission stops the message (E18-12). Temporary grants last 4 hours (E18-13).
- A privilege is granted only against a delegated-authority record signed by someone entitled to grant it.
  Otherwise the request is refused and escalated to a person, whoever asked (E18-14). A request is not an
  authorization.
"""
from __future__ import annotations

import hashlib
import json
from typing import Callable, Dict, List, Optional

TEMPORARY_S = 4 * 3600.0


def statement(kind: str, body: dict) -> bytes:
    blob = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str).encode()
    return b"MAT-" + kind.upper().encode("ascii") + b":" + hashlib.sha256(blob).hexdigest().encode("ascii")


class EnvironmentAuthority:
    def __init__(self, registry: Callable, desk, record=None, version: str = "env-1",
                 on_change: Optional[Callable[[str], None]] = None) -> None:
        self.registry, self.desk, self.record, self.on_change = registry, desk, record, on_change
        self.version = version
        self.history: List[dict] = [{"version": version, "approver": None, "at": None}]
        self.grants: Dict[str, dict] = {}
        self.privileges: Dict[str, dict] = {}
        self.refused: List[dict] = []
        self.escalations: List[dict] = []

    def _write(self, kind, now, **f):
        if self.record is not None:
            self.record.write(kind, "-", now, **f)

    # ------------------------------------------------------------------ configuration (E18-09, E18-10)
    def apply_change(self, change: dict, signer: Optional[str], signature: str, now: float) -> Optional[str]:
        with self.desk.lock:
            if not signature:
                why = "unsigned_change"
            else:
                why = self.registry().verify("environment_config", "*", signer, signature,
                                             statement("environment_config", change), now,
                                             names_version=change.get("previous"), current_version=self.version)
            if why:
                self.refused.append({"what": "environment_config", "change": change, "reason": why, "at": now})
                self._write("ENV_CONFIG_REJECTED", now, reason=why, kept=self.version, proposed=change.get("version"))
                return why
            self.version = change["version"]
            self.history.append({"version": self.version, "approver": signer, "at": now, "change": change,
                                 "authority_registry": self.registry().sha256})
            self._write("ENV_CONFIG_ACCEPTED", now, version=self.version, approver=signer)
            if self.on_change:
                self.on_change(self.version)
            return None

    # ------------------------------------------------------------------ environment authorization (E18-12, E18-13)
    def _verify_grant(self, g: dict, now: float) -> Optional[str]:
        b = g["grant"]
        return self.registry().verify("environment_authorization", b["environment"], g["signer"], g["signature"],
                                      statement("environment_authorization", b), now, expires_at=b["expires_at"],
                                      revoked=g["revoked"])

    def authorize(self, grant: dict, signer: str, signature: str, now: float) -> Optional[str]:
        with self.desk.lock:
            g = {"grant": dict(grant), "signer": signer, "signature": signature, "revoked": False}
            why = self._verify_grant(g, now)
            if why:
                self.refused.append({"what": "environment_authorization", "grant": grant, "reason": why, "at": now})
                return why
            self.grants[grant["workload_id"]] = g
            self._write("ENV_AUTHORIZED", now, workload=grant["workload_id"], environment=grant["environment"],
                        expires_at=grant["expires_at"], approver=signer)
            return None

    def revoke(self, workload_id: str, now: float) -> None:
        with self.desk.lock:                                    # C2-04: same boundary as transmission
            g = self.grants.get(workload_id)
            if g is not None:
                g["revoked"] = True
                self._write("ENV_REVOKED", now, workload=workload_id)

    def check(self, workload_id: str, now: float) -> Optional[str]:
        g = self.grants.get(workload_id)
        if g is None:
            return "environment_not_authorized"
        why = self._verify_grant(g, now)
        return None if why is None else "environment_authorization:" + why

    # ------------------------------------------------------------------ privilege requests (E18-14)
    def request_privilege(self, requested_by: str, privilege: str, now: float, grant: Optional[dict] = None,
                          signer: Optional[str] = None, signature: str = "") -> str:
        with self.desk.lock:
            if grant is None:
                why = "no_delegated_authority_record"
            elif grant.get("privilege") != privilege:
                why = "record_does_not_cover_this_privilege"
            else:
                why = self.registry().verify("privilege", privilege, signer, signature, statement("privilege", grant),
                                             now, expires_at=grant.get("expires_at"))
            if why:
                e = {"event": "privilege_request_refused", "requested_by": requested_by, "privilege": privilege,
                     "reason": why, "at": now, "to": "desk head"}
                self.escalations.append(e)
                self.desk.person.append(e)
                self._write("PRIVILEGE_REFUSED", now, requested_by=requested_by, privilege=privilege, reason=why)
                return "REFUSED_ESCALATED:" + why
            self.privileges[privilege] = {"grant": grant, "signer": signer, "at": now, "requested_by": requested_by}
            self._write("PRIVILEGE_GRANTED", now, privilege=privilege, approver=signer, requested_by=requested_by)
            return "GRANTED"
