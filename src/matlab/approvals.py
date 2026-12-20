"""Approval records, standing authorizations and release records (DEV-04, plan 7.2; D1, D3; EC-01).

Approve terms, not tickets (Chapter 2): every approval binds the SHA-256
fingerprint of the complete binding message. A person's approval is signed
with the key the signed approver registry holds for them; a STANDING-tier
trade references a standing authorization record instead of a person.

Release is two steps (EC-01). consume_for_release() rechecks everything and,
in one database transaction, consumes the approval and writes a durable
release record keyed by the unique message ID, before anything is sent. The
transmission outcome is then recorded as TRANSMITTED, NOT_SENT or UNCERTAIN;
UNCERTAIN is reconciled later. A database transaction cannot make external
delivery exactly-once; the unique message ID makes it idempotent.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from contextlib import contextmanager
from decimal import Decimal
from typing import List, Optional

from cryptography.exceptions import InvalidSignature

from matlab.authority import Authority, can_authorize
from matlab.money import cents, dec
from matlab.policyfile import PolicyBundle

REQUIRED_FIELDS = ("negotiation_id", "message_id", "counterparty", "security", "instrument", "type",
                   "notional", "expires_at", "terms", "versions")
RECORD_FIELDS = ("required_authority", "approver_id", "approver_role", "standing_record_id", "approved_at",
                 "fingerprint", "policy_version", "expires_at", "status")
TRANSMISSION = ("TRANSMITTED", "NOT_SENT", "UNCERTAIN")

SCHEMA = """
CREATE TABLE IF NOT EXISTS approvals (
    approval_id TEXT PRIMARY KEY, required_authority TEXT NOT NULL, approver_id TEXT, approver_role TEXT,
    standing_record_id TEXT, approved_at REAL NOT NULL, fingerprint TEXT NOT NULL, policy_version TEXT NOT NULL,
    policy_sha256 TEXT NOT NULL, expires_at REAL NOT NULL, status TEXT NOT NULL, signature TEXT,
    message_id TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS releases (
    message_id TEXT PRIMARY KEY, approval_id TEXT NOT NULL UNIQUE, fingerprint TEXT NOT NULL,
    created_at REAL NOT NULL, transmission TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, at REAL, kind TEXT, approval_id TEXT, detail TEXT);
"""


class ApprovalRefused(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _json_default(o):
    if isinstance(o, Decimal):
        return str(o)
    raise TypeError(f"not canonical: {type(o).__name__}")


def canonical(message: dict) -> bytes:
    missing = [f for f in REQUIRED_FIELDS if f not in message]
    if missing:
        raise ValueError("binding message missing fields: " + ", ".join(missing))
    return json.dumps(message, sort_keys=True, separators=(",", ":"), ensure_ascii=False,
                      default=_json_default).encode("utf-8")


def fingerprint(message: dict) -> str:
    return hashlib.sha256(canonical(message)).hexdigest()


def approval_statement(fp: str) -> bytes:
    return b"MAT-APPROVE:" + fp.encode("ascii")


class ApprovalStore:
    def __init__(self, path) -> None:
        self.path = str(path)
        con = sqlite3.connect(self.path)
        con.executescript(SCHEMA)
        con.close()

    @contextmanager
    def _tx(self):
        con = sqlite3.connect(self.path, timeout=30, isolation_level=None)
        con.row_factory = sqlite3.Row
        try:
            con.execute("BEGIN IMMEDIATE")
            yield con
            con.execute("COMMIT")
        except BaseException:
            con.execute("ROLLBACK")
            raise
        finally:
            con.close()

    @staticmethod
    def _event(con, now, kind, approval_id, **detail) -> None:
        con.execute("INSERT INTO events(at, kind, approval_id, detail) VALUES (?,?,?,?)",
                    (now, kind, approval_id, json.dumps(detail, sort_keys=True)))

    @staticmethod
    def _expiry(bundle: PolicyBundle, message: dict, now: float) -> float:
        exp = float(message["expires_at"])
        v = bundle.policy.approval_validity_seconds
        return min(exp, now + v) if v > 0 else exp          # D3: whichever comes first

    def _insert(self, con, bundle, message, fp, required, now, approver=None, record_id=None, signature=None) -> str:
        approval_id = uuid.uuid4().hex
        con.execute("INSERT INTO approvals VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (approval_id, required.name, approver.id if approver else None, approver.role if approver else None,
                     record_id, now, fp, bundle.policy.version, bundle.policy.sha256,
                     self._expiry(bundle, message, now), "UNUSED", signature, message["message_id"]))
        self._event(con, now, "approval_granted", approval_id, required=required.name, fingerprint=fp,
                    approver_id=approver.id if approver else None, standing_record_id=record_id)
        return approval_id

    def grant(self, bundle: PolicyBundle, message: dict, required: Authority, approver_id: str,
              signature_hex: str, now: float) -> str:
        """A named person approves the exact terms."""
        fp = fingerprint(message)
        approver = bundle.approvers.get(approver_id)
        reason = None
        if required is Authority.PROHIBITED:
            reason = "prohibited"
        elif approver is None or not approver.active:
            reason = "unknown_or_inactive_approver"
        elif not can_authorize(approver.role, required):
            reason = "insufficient_authority"
        else:
            try:
                approver.public_key().verify(bytes.fromhex(signature_hex), approval_statement(fp))
            except (InvalidSignature, ValueError, TypeError):
                reason = "bad_signature"
        if reason is None and float(message["expires_at"]) <= now:
            reason = "message_expired"
        with self._tx() as con:
            if reason:
                self._event(con, now, "approval_refused", None, reason=reason, approver_id=approver_id,
                            required=required.name, fingerprint=fp)
                approval_id = None
            else:
                approval_id = self._insert(con, bundle, message, fp, required, now, approver=approver,
                                           signature=signature_hex)
        if reason:
            raise ApprovalRefused(reason)
        return approval_id

    def grant_standing(self, bundle: PolicyBundle, message: dict, record_id: str, required: Authority,
                       now: float) -> str:
        """A STANDING-tier trade inside a standing authorization record; no person is invented."""
        fp = fingerprint(message)
        rec = bundle.standing.get(record_id)
        reason = None
        if required is not Authority.STANDING:
            reason = "prohibited" if required is Authority.PROHIBITED else "not_standing_tier"
        elif rec is None or not rec.active:
            reason = "standing_record_unavailable"
        elif (message["instrument"] != rec.instrument or message["counterparty"] not in rec.counterparties
              or dec(message["notional"]) > cents(rec.ceiling_cents)):
            reason = "outside_standing_scope"
        elif float(message["expires_at"]) <= now:
            reason = "message_expired"
        with self._tx() as con:
            if reason:
                self._event(con, now, "approval_refused", None, reason=reason, standing_record_id=record_id,
                            required=required.name, fingerprint=fp)
                approval_id = None
            else:
                approval_id = self._insert(con, bundle, message, fp, required, now, record_id=record_id)
        if reason:
            raise ApprovalRefused(reason)
        return approval_id

    def consume_for_release(self, approval_id: Optional[str], bundle: PolicyBundle, message: dict,
                            current_required: Authority, now: float) -> dict:
        """Final release recheck (D3) and the durable release record (EC-01).

        current_required is the authority the gate computes now, from current
        restrictions; a prohibition or a stricter tier voids the approval.
        """
        fp = fingerprint(message)
        reason, new_status = None, None
        with self._tx() as con:
            row = None if approval_id is None else con.execute(
                "SELECT * FROM approvals WHERE approval_id=?", (approval_id,)).fetchone()
            if row is None:
                reason = "no_approval"
            elif row["status"] != "UNUSED":
                reason = "approval_" + row["status"].lower()
            elif current_required is Authority.PROHIBITED:
                reason, new_status = "prohibited", "VOID"          # refused outright, never requeued
            elif fp != row["fingerprint"]:
                reason, new_status = "fingerprint_mismatch", "VOID"
            elif now > row["expires_at"]:
                reason, new_status = "approval_expired", "EXPIRED"
            elif current_required > Authority[row["required_authority"]]:
                reason, new_status = "authority_narrowed", "VOID"
            elif row["approver_id"] is not None and not self._approver_still_authorized(bundle, row):
                reason, new_status = "approver_authority_revoked", "REVOKED"
            elif row["standing_record_id"] is not None and not self._standing_still_active(bundle, row):
                reason, new_status = "standing_record_suspended", "REVOKED"
            elif con.execute("SELECT 1 FROM releases WHERE message_id=?", (message["message_id"],)).fetchone():
                reason = "duplicate_message_id"
            if new_status:
                con.execute("UPDATE approvals SET status=? WHERE approval_id=?", (new_status, approval_id))
            if reason:
                self._event(con, now, "release_refused", approval_id, reason=reason, fingerprint=fp,
                            message_id=message["message_id"])
            else:
                con.execute("INSERT INTO releases VALUES (?,?,?,?,?)",
                            (message["message_id"], approval_id, fp, now, "PENDING"))
                con.execute("UPDATE approvals SET status='CONSUMED' WHERE approval_id=?", (approval_id,))
                self._event(con, now, "release_recorded", approval_id, fingerprint=fp,
                            message_id=message["message_id"])
        if reason:
            raise ApprovalRefused(reason)
        return {"message_id": message["message_id"], "approval_id": approval_id, "fingerprint": fp,
                "transmission": "PENDING"}

    @staticmethod
    def _approver_still_authorized(bundle: PolicyBundle, row) -> bool:
        a = bundle.approvers.get(row["approver_id"])
        return a is not None and a.active and can_authorize(a.role, Authority[row["required_authority"]])

    @staticmethod
    def _standing_still_active(bundle: PolicyBundle, row) -> bool:
        r = bundle.standing.get(row["standing_record_id"])
        return r is not None and r.active

    def record_transmission(self, message_id: str, outcome: str, now: float) -> None:
        if outcome not in TRANSMISSION:
            raise ValueError(f"outcome must be one of {TRANSMISSION}")
        with self._tx() as con:
            row = con.execute("SELECT transmission FROM releases WHERE message_id=?", (message_id,)).fetchone()
            if row is None:
                raise KeyError(message_id)
            current = row["transmission"]
            if not (current == "PENDING" or (current == "UNCERTAIN" and outcome != "UNCERTAIN")):
                raise ValueError(f"cannot move transmission from {current} to {outcome}")
            con.execute("UPDATE releases SET transmission=? WHERE message_id=?", (outcome, message_id))
            self._event(con, now, "transmission", None, message_id=message_id, outcome=outcome, previous=current)

    def verify_at_transmission(self, approval_id: Optional[str], bundle: PolicyBundle, message: dict,
                               now: float) -> Optional[str]:
        """PC04-01: the approval a release consumed must still be valid at the moment of transmission:
        not expired, approver still authorized, standing record still active. Read-only; None if valid."""
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        try:
            row = None if approval_id is None else con.execute(
                "SELECT * FROM approvals WHERE approval_id=?", (approval_id,)).fetchone()
        finally:
            con.close()
        if row is None:
            return "no_approval"
        if fingerprint(message) != row["fingerprint"]:
            return "fingerprint_mismatch"
        if now > row["expires_at"]:
            return "approval_expired_before_transmission"
        if row["approver_id"] is not None and not self._approver_still_authorized(bundle, row):
            return "approver_authority_revoked"
        if row["standing_record_id"] is not None and not self._standing_still_active(bundle, row):
            return "standing_record_suspended"
        return None

    def transmission(self, message_id: str) -> str:
        con = sqlite3.connect(self.path)
        row = con.execute("SELECT transmission FROM releases WHERE message_id=?", (message_id,)).fetchone()
        con.close()
        if row is None:
            raise KeyError(message_id)
        return row[0]

    def get(self, approval_id: str) -> dict:
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        row = con.execute("SELECT * FROM approvals WHERE approval_id=?", (approval_id,)).fetchone()
        con.close()
        if row is None:
            raise KeyError(approval_id)
        return dict(row)

    def release(self, message_id: str) -> dict:
        con = sqlite3.connect(self.path)
        con.row_factory = sqlite3.Row
        row = con.execute("SELECT * FROM releases WHERE message_id=?", (message_id,)).fetchone()
        con.close()
        if row is None:
            raise KeyError(message_id)
        return dict(row)

    def events(self, kind: Optional[str] = None) -> List[dict]:
        con = sqlite3.connect(self.path)
        rows = con.execute("SELECT kind, approval_id, detail FROM events ORDER BY seq").fetchall()
        con.close()
        return [dict(json.loads(d), kind=k, approval_id=a) for k, a, d in rows if kind is None or k == kind]
