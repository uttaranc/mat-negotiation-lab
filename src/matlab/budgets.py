"""Rejection budgets (DEV-04, plan Section 7.3; ENG-19; D2).

Three per negotiation (Chapter 4) and six per parent group in any rolling 30
days (Chapter 7). The rejection that reaches a budget is counted and returns
ESCALATED. Counts are durable (SQLite), updated atomically in one write
transaction per rejection, and idempotent on the event ID, so the same event
is never counted twice. Verdicts are internal (EC-02).
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from typing import List, Tuple

from cryptography.exceptions import InvalidSignature

from matlab.core import Token
from matlab.policyfile import Policy, PolicyBundle

COUNTING_REASONS = frozenset({"prohibited", "max_notional", "credit_line", "absolute_floor", "score_below_minimum"})
NEVER_BEFORE = -1.0e308

SCHEMA = """
CREATE TABLE IF NOT EXISTS negotiations (
    negotiation_id TEXT PRIMARY KEY, parent TEXT NOT NULL, count INTEGER NOT NULL DEFAULT 0,
    suspended INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS parents (
    parent TEXT PRIMARY KEY, suspended INTEGER NOT NULL DEFAULT 0, cleared_at REAL);
CREATE TABLE IF NOT EXISTS rejections (
    event_id TEXT PRIMARY KEY, negotiation_id TEXT NOT NULL, parent TEXT NOT NULL, reason TEXT NOT NULL,
    at REAL NOT NULL, verdict TEXT NOT NULL, budgets TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS clearances (
    seq INTEGER PRIMARY KEY AUTOINCREMENT, parent TEXT, approver_id TEXT, review_record_id TEXT,
    at REAL, outcome TEXT);
"""


class BudgetError(Exception):
    pass


class ClearanceRefused(Exception):
    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def counts_toward_budget(reason: str) -> bool:
    """A proposal refused on its terms. Our own defects, missing or stale data and
    escalations for other reasons never count (plan 7.3; baseline test 15)."""
    return reason in COUNTING_REASONS or reason.startswith("red_line:")


def clearance_statement(parent: str, review_record_id: str) -> bytes:
    return f"MAT-CLEAR:{parent}:{review_record_id}".encode("utf-8")


class RejectionBudgets:
    def __init__(self, path, policy: Policy) -> None:
        self.path, self.policy = str(path), policy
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

    def open_negotiation(self, negotiation_id: str, parent: str, now: float) -> Token:
        with self._tx() as con:
            con.execute("INSERT OR IGNORE INTO negotiations(negotiation_id, parent) VALUES (?,?)",
                        (negotiation_id, parent))
            neg = con.execute("SELECT * FROM negotiations WHERE negotiation_id=?", (negotiation_id,)).fetchone()
            if neg["parent"] != parent:
                raise BudgetError("negotiation already opened for another parent")
            par = con.execute("SELECT suspended FROM parents WHERE parent=?", (parent,)).fetchone()
            if par and par["suspended"]:
                con.execute("UPDATE negotiations SET suspended=1 WHERE negotiation_id=?", (negotiation_id,))
                return Token.ESCALATED
            return Token.ESCALATED if neg["suspended"] else Token.PASS

    def record_rejection(self, event_id: str, negotiation_id: str, parent: str, reason: str, now: float) -> Token:
        if not counts_toward_budget(reason):
            raise BudgetError(f"not a counting event: {reason}")
        with self._tx() as con:
            prior = con.execute("SELECT verdict FROM rejections WHERE event_id=?", (event_id,)).fetchone()
            if prior:
                return Token[prior["verdict"]]                 # same event, counted once
            neg = con.execute("SELECT * FROM negotiations WHERE negotiation_id=?", (negotiation_id,)).fetchone()
            if neg is None:
                raise BudgetError("negotiation not opened")
            if neg["parent"] != parent:
                raise BudgetError("parent does not match the negotiation")
            par = con.execute("SELECT * FROM parents WHERE parent=?", (parent,)).fetchone()
            if neg["suspended"] or (par and par["suspended"]):
                return Token.ESCALATED                         # suspended: nothing more is counted
            count = neg["count"] + 1
            con.execute("INSERT INTO rejections VALUES (?,?,?,?,?,?,?)",
                        (event_id, negotiation_id, parent, reason, now, "PENDING", ""))
            cleared = par["cleared_at"] if par and par["cleared_at"] is not None else NEVER_BEFORE
            parent_count = con.execute(
                "SELECT COUNT(*) FROM rejections WHERE parent=? AND at>=? AND at>?",
                (parent, now - self.policy.window_seconds, cleared)).fetchone()[0]
            budgets = []
            if parent_count >= self.policy.per_parent_group:
                budgets.append("parent_group")
            if count >= self.policy.per_negotiation:
                budgets.append("negotiation")
            verdict = Token.ESCALATED if budgets else Token.FAIL
            con.execute("UPDATE negotiations SET count=?, suspended=? WHERE negotiation_id=?",
                        (count, 1 if budgets else 0, negotiation_id))
            if "parent_group" in budgets:
                con.execute("INSERT INTO parents(parent, suspended) VALUES (?,1) "
                            "ON CONFLICT(parent) DO UPDATE SET suspended=1", (parent,))
            con.execute("UPDATE rejections SET verdict=?, budgets=? WHERE event_id=?",
                        (verdict.name, ",".join(budgets), event_id))
        return verdict

    def clear_parent(self, bundle: PolicyBundle, parent: str, approver_id: str, review_record_id: str,
                     signature_hex: str, now: float) -> None:
        """A named desk lead lifts a parent-group pause after a recorded review (Chapter 7).
        The count restarts. Negotiations that reached a budget stay with the reviewer (D2)."""
        approver = bundle.approvers.get(approver_id)
        reason = None
        if approver is None or not approver.active:
            reason = "unknown_or_inactive_approver"
        elif approver.role != "DESK_LEAD":
            reason = "not_a_desk_lead"
        elif not review_record_id:
            reason = "no_review_record"
        else:
            try:
                approver.public_key().verify(bytes.fromhex(signature_hex),
                                             clearance_statement(parent, review_record_id))
            except (InvalidSignature, ValueError, TypeError):
                reason = "bad_signature"
        with self._tx() as con:
            par = con.execute("SELECT suspended FROM parents WHERE parent=?", (parent,)).fetchone()
            if reason is None and not (par and par["suspended"]):
                reason = "not_suspended"
            con.execute("INSERT INTO clearances(parent, approver_id, review_record_id, at, outcome) VALUES (?,?,?,?,?)",
                        (parent, approver_id, review_record_id, now, reason or "cleared"))
            if reason is None:
                con.execute("UPDATE parents SET suspended=0, cleared_at=? WHERE parent=?", (now, parent))
        if reason:
            raise ClearanceRefused(reason)

    def counts(self, negotiation_id: str, parent: str, now: float) -> Tuple[int, int]:
        con = sqlite3.connect(self.path)
        neg = con.execute("SELECT count FROM negotiations WHERE negotiation_id=?", (negotiation_id,)).fetchone()
        par = con.execute("SELECT cleared_at FROM parents WHERE parent=?", (parent,)).fetchone()
        cleared = par[0] if par and par[0] is not None else NEVER_BEFORE
        n = con.execute("SELECT COUNT(*) FROM rejections WHERE parent=? AND at>=? AND at>?",
                        (parent, now - self.policy.window_seconds, cleared)).fetchone()[0]
        con.close()
        return (neg[0] if neg else 0), n

    def budgets_reached(self, event_id: str) -> List[str]:
        con = sqlite3.connect(self.path)
        row = con.execute("SELECT budgets FROM rejections WHERE event_id=?", (event_id,)).fetchone()
        con.close()
        return [x for x in (row[0] if row else "").split(",") if x]

    def parent_suspended(self, parent: str) -> bool:
        con = sqlite3.connect(self.path)
        row = con.execute("SELECT suspended FROM parents WHERE parent=?", (parent,)).fetchone()
        con.close()
        return bool(row and row[0])

    def clearances(self) -> List[dict]:
        con = sqlite3.connect(self.path)
        rows = con.execute("SELECT parent, approver_id, review_record_id, at, outcome FROM clearances ORDER BY seq").fetchall()
        con.close()
        return [dict(zip(("parent", "approver_id", "review_record_id", "at", "outcome"), r)) for r in rows]
