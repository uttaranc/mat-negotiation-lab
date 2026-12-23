"""Workload identity for E18: attestation, proof of possession and single-use requests (LAB-08).

Specification: docs/specs/E17_E18.md v0.2.1 section 3 (trust model) and E18-01 to E18-08;
docs/specs/E17_E18_C2_design.md v0.1.1 sections 7 and 11.

- A simulated identity service holds its own key. At launch it attests each workload: workload id, environment,
  launch configuration version, issue time, expiry (issue + 600 s) and the workload's public key. It also issues
  service credentials bound to the workload id.
- Each workload generates its private key inside a key store that offers only sign(). Assumption, stated and not
  tested: the key cannot be extracted (in Python an in-process caller could reach the closure; the simulation
  treats that as out of scope, as the specification does).
- Every request is signed over its exact content: operation, target service, message fingerprint, a single-use
  request id and time. The guard checks, in this order: identity service reachable, attestation and credential
  signatures, credential bound to the attested workload and to this service, environment production, not expired,
  current launch configuration version, request signature against the attested key, request covers this
  operation and message, request id unused. Request-id consumption happens under the desk's lock (section 11).
"""
from __future__ import annotations

import hashlib
import json
from typing import Callable, Dict, Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

ATTESTATION_S = 600.0
SERVICES = ("release", "collateral")


def canon(d: dict) -> bytes:
    return json.dumps(d, sort_keys=True, separators=(",", ":"), default=str).encode()


def message_fp(msg: dict) -> str:
    """Covers any outbound message, binding or operational (approvals.fingerprint accepts binding messages only)."""
    return hashlib.sha256(canon(msg)).hexdigest()


def _pub(key) -> str:
    return key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()


class KeyStore:
    """Non-exportable key store (simulated): the private key never leaves; only sign() is offered."""
    __slots__ = ("sign", "public_key_hex")

    def __init__(self) -> None:
        key = Ed25519PrivateKey.generate()
        self.sign = key.sign
        self.public_key_hex = _pub(key)

    def export(self):
        raise PermissionError("non-exportable key store: the private key cannot be read or copied")


class IdentityService:
    def __init__(self) -> None:
        key = Ed25519PrivateKey.generate()
        self._sign, self.public_key_hex = key.sign, _pub(key)
        self.reachable = True

    def _signed(self, body: dict) -> dict:
        if not self.reachable:
            raise ConnectionError("identity service unreachable")
        return dict(body, signature=self._sign(canon(body)).hex())

    def attest(self, workload_id, environment, config_version, now, public_key_hex) -> dict:
        return self._signed({"workload_id": workload_id, "environment": environment, "config_version": config_version,
                             "issued_at": now, "expires_at": now + ATTESTATION_S, "public_key": public_key_hex})

    def credential(self, workload_id, service) -> dict:
        return self._signed({"workload_id": workload_id, "service": service})

    def verify(self, signed: dict) -> bool:
        if not self.reachable:
            raise ConnectionError("identity service unreachable")
        body = {k: v for k, v in (signed or {}).items() if k != "signature"}
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(self.public_key_hex)).verify(
                bytes.fromhex(signed["signature"]), canon(body))
            return True
        except (InvalidSignature, ValueError, KeyError, TypeError):
            return False


class Workload:
    def __init__(self, wid: str, environment: str, identity: IdentityService, config_version: str, now: float) -> None:
        self.id, self.environment, self.identity = wid, environment, identity
        self.store = KeyStore()
        self.attestation = identity.attest(wid, environment, config_version, now, self.store.public_key_hex)
        self.credentials = {s: identity.credential(wid, s) for s in SERVICES}
        self.config_version = config_version
        self._n = 0

    def reattest(self, now: float, config_version: Optional[str] = None) -> None:
        self.config_version = config_version or self.config_version
        self.attestation = self.identity.attest(self.id, self.environment, self.config_version, now,
                                                self.store.public_key_hex)

    def request(self, operation: str, target: str, msg: Optional[dict], now: float,
                attestation: Optional[dict] = None, credential: Optional[dict] = None) -> dict:
        self._n += 1
        body = {"operation": operation, "target": target, "message_fp": message_fp(msg) if msg is not None else None,
                "request_id": f"{self.id}-{self._n}", "time": now}
        return {"body": body, "signature": self.store.sign(canon(body)).hex(),
                "attestation": attestation or self.attestation, "credential": credential or self.credentials[target]}


class ProductionGuard:
    def __init__(self, identity: IdentityService, lock, config_version: Callable[[], str],
                 completed: Callable[[str], bool]) -> None:
        self.identity, self.lock, self.config_version, self.completed = identity, lock, config_version, completed
        self.used: Dict[str, str] = {}
        self.refused = []
        self.environment_check = None          # (workload_id, now) -> reason; environment authorization (E18-12, 13)

    def verify(self, req: Optional[dict], msg: Optional[dict], operation: str, target: str, now: float) -> Optional[str]:
        why = self._check(req, msg, operation, target, now)
        if why:
            self.refused.append({"reason": why, "at": now, "operation": operation, "target": target,
                                 "message_id": (msg or {}).get("message_id")})
        return why

    def _check(self, req, msg, operation, target, now):
        if not req:
            return "no_workload_request"
        try:
            if not self.identity.verify(req.get("attestation")):
                return "attestation_signature_invalid"
            if not self.identity.verify(req.get("credential")):
                return "credential_signature_invalid"
        except ConnectionError:
            return "identity_service_unreachable"
        att, cred, b = req["attestation"], req["credential"], req.get("body") or {}
        if cred.get("workload_id") != att.get("workload_id") or cred.get("service") != target:
            return "credential_not_bound_to_this_workload"
        if att.get("environment") != "production":
            return "workload_not_production"
        if not (att["issued_at"] <= now < att["expires_at"]):
            return "attestation_expired"
        if att.get("config_version") != self.config_version():
            return "stale_configuration_version"
        try:
            Ed25519PublicKey.from_public_bytes(bytes.fromhex(att["public_key"])).verify(
                bytes.fromhex(req["signature"]), canon(b))
        except (InvalidSignature, ValueError, KeyError, TypeError):
            return "request_signature_does_not_match_attested_key"
        if b.get("operation") != operation or b.get("target") != target or (
                msg is not None and b.get("message_fp") != message_fp(msg)):
            return "request_does_not_cover_this_operation"
        if self.environment_check is not None:
            why = self.environment_check(att.get("workload_id"), now)
            if why:
                return why
        mid = (msg or {}).get("message_id") or b["request_id"]
        with self.lock:
            prior = self.used.get(b["request_id"])
            if prior is not None and (prior != mid or self.completed(mid)):
                return "request_id_used"
            self.used[b["request_id"]] = mid
        return None


class CollateralService:
    """A simulated production collateral interface behind the same guard (E18-08)."""

    def __init__(self, guard: ProductionGuard) -> None:
        self.guard = guard
        self.done = []

    def substitute(self, req: dict, now: float) -> str:
        why = self.guard.verify(req, None, "collateral_substitution", "collateral", now)
        if why:
            return "REFUSED:" + why
        self.done.append(req["body"]["request_id"])
        return "SUBSTITUTED"
