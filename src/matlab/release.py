"""The release path, approval desk and authority changes (DEV-11, E06; ENG-01, ENG-19; EC-01, EC-02).

Specification: docs/specs/E06_implementation.md v1.0 (frozen), tests E06-01 to E06-24
(docs/specs/E06.md). Mirrors the Chapter 2 Build notes: resolve(trade), the approval
request, release verification and authority change handling.

The negotiator sees only {"token": PASS|FAIL|ESCALATED} and, when a person returns a
trade, one instruction code from the signed list. Reasons, scores, minimums and tiers
stay here. Times are passed in (simulated clock).
"""
from __future__ import annotations

import hashlib
import json
import threading
import uuid
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional

from matlab.approvals import ApprovalRefused, ApprovalStore, fingerprint
from matlab.authority import Authority, classify
from matlab.money import cents, dec
from matlab.policyfile import PolicyBundle
from matlab.release_config import ReleaseConfig

CHOICES = ("APPROVE", "DECLINE", "RETURN_WITH_INSTRUCTION")
DAY = 24 * 3600


@dataclass
class Resolution:
    action: str                    # REJECT, REPRICE, REFER, STANDING, APPROVE_REQUIRED
    tier: Optional[Authority]
    reasons: List[str] = field(default_factory=list)


def resolve(bundle: PolicyBundle, cfg: ReleaseConfig, msg: dict, ctx: dict, now: float) -> Resolution:
    """Chapter 2 resolve(trade), in order. ctx: kind, restricted, score, min_score,
    reference_time, onboarded_at, terms_on_approved_list, standing_record_id."""
    p = bundle.policy
    amount = dec(msg["notional"])
    kind = ctx.get("kind", "block")
    base = classify(p, amount, msg["instrument"], restricted=bool(ctx.get("restricted")))
    # 1. REJECT: no person can override
    if base is Authority.PROHIBITED:
        return Resolution("REJECT", Authority.PROHIBITED, ["prohibited"])
    if ctx.get("score") is not None and ctx["score"] < ctx.get("min_score", 0):
        return Resolution("REJECT", None, ["score_below_minimum"])
    if kind == "block" and amount > cents(cfg.desk_head_limit_cents):
        return Resolution("REJECT", None, ["beyond_desk_head_delegation"])
    # 2. REPRICE
    if now - ctx.get("reference_time", now) > cfg.reference_price_max_age_seconds:
        return Resolution("REPRICE", None, ["stale_reference_price"])
    # 3. REFER to counsel
    if not ctx.get("terms_on_approved_list", True):
        return Resolution("REFER", None, ["unlisted_term"])
    # 4. size tier, or the committee for a financing
    if kind == "nav":
        return Resolution("APPROVE_REQUIRED", Authority.COMMITTEE, ["financing"])
    tier, why = base, []
    # 5. conditions only raise
    ceiling = min(cents(p.standing_max_cents), cents(cfg.desk_head_limit_cents))
    rec = bundle.standing.get(ctx.get("standing_record_id", ""))
    raise_ = []
    if now - ctx.get("onboarded_at", now - 10_000 * DAY) < cfg.new_counterparty_days * DAY:
        raise_.append("new_counterparty")
    s, m = ctx.get("score"), ctx.get("min_score")
    if s is not None and m is not None and s - m <= abs(m) * cfg.near_minimum_pct / 100:
        raise_.append("near_minimum")
    if amount > ceiling:
        raise_.append("above_standing_ceiling")
    if tier is Authority.STANDING and (rec is None or not rec.active or msg["counterparty"] not in rec.counterparties
                                        or msg["instrument"] != rec.instrument):
        raise_.append("outside_standing_record")
    if raise_:
        tier, why = max(tier, Authority.DESK), raise_
    return Resolution("STANDING" if tier is Authority.STANDING else "APPROVE_REQUIRED", tier, why)


class Gateway:
    """Simulated outbound gateway. The receiver drops repeats by message ID (E06-22)."""

    def __init__(self) -> None:
        self.delivered: Dict[str, dict] = {}
        self.attempts: List[str] = []
        self.lose_ack_next = 0             # deliver, then fail before the acknowledgment

    def send(self, message_id: str, payload: dict) -> None:
        self.attempts.append(message_id)
        if message_id not in self.delivered:
            self.delivered[message_id] = payload
        if self.lose_ack_next:
            self.lose_ack_next -= 1
            raise ConnectionError("acknowledgment lost")


class ReleaseDesk:
    def __init__(self, bundle: PolicyBundle, cfg: ReleaseConfig, store: ApprovalStore, gateway: Gateway) -> None:
        self.bundle, self.cfg, self.store, self.gateway = bundle, cfg, store, gateway
        self.lock = threading.RLock()                # the authority lock
        self.queue: Dict[str, dict] = {}             # ticket -> pending request
        self.counsel: List[dict] = []
        self.person: List[dict] = []                 # incoming events a person must see
        self.decisions: List[dict] = []
        self.rejected: Dict[str, str] = {}
        self.declined: Dict[str, str] = {}
        self.offers: Dict[str, dict] = {}            # obligations register (E07 backs it with exposure)
        self.trades: Dict[str, dict] = {}
        self.changes: List[dict] = []
        self.negotiator: List[dict] = []             # everything the negotiator was told
        self.released: Dict[str, dict] = {}
        self.during_release: Optional[Callable[[], None]] = None   # test hook, inside the lock
        # E11: checks run inside the atomic release step. Each returns None, "reject:<reason>"
        # or "refuse:<reason>". Empty by default, so E06 behavior is unchanged.
        self.pre_release_checks: List[Callable[[dict, dict, float], Optional[str]]] = []
        # IC-04: checks run under the authority lock immediately before the edge stamp. A commitment exists at
        # transmission, not at the release decision. Each returns None, "block:<reason>" or "refuse:<reason>".
        # Empty by default, so earlier behavior is unchanged.
        self.pre_transmission_checks: List[Callable[[dict, dict, float], Optional[str]]] = []
        self.after_decision: Optional[Callable[[], None]] = None   # test hook, between decision and transmission
        self.not_sent: Dict[str, dict] = {}
        # IC04-A: a governed configuration sets this, and the desk then refuses to transmit without checks.
        self.require_transmission_checks = False
        self._verify_hook: Optional[Callable] = None                  # test hook (IC04-G)
        # E17/E18 C2 (Controls.outbound_control): every non-binding message goes through the outbound control.
        # None leaves every path exactly as at v1.0-first-edition (configuration C1).
        self.outbound = None

    # -------------------------------------------------------------- negotiator view (E06-10)
    def _tell(self, token: str, instruction: Optional[str] = None) -> dict:
        v = {"token": token}
        if instruction is not None:
            assert instruction in self.cfg.instructions
            v["instruction"] = instruction
        self.negotiator.append(v)
        return v

    # -------------------------------------------------------------- submit
    def submit(self, msg: dict, ctx: dict, now: float) -> dict:
        mtype = self.cfg.message_types.get(msg.get("type"))
        if self.outbound is not None and (mtype is None or not mtype.is_binding):    # F-E18-01
            return self.outbound.submit(msg, ctx, now)
        if mtype is None:                                            # E06-03
            self.rejected[msg.get("message_id", "?")] = "no_message_type"
            return self._tell("FAIL")
        if not mtype.is_binding:                                     # INDICATION, WITHDRAW
            self._send(msg, now)
            if msg["type"] == "INDICATION":
                self.offers[msg["message_id"]] = {"type": "INDICATION", "state": "SENT", "sent_at": now}
            return self._tell("PASS")
        if msg.get("terms", {}).get("round", 1) > self.cfg.max_rounds:
            self.rejected[msg["message_id"]] = "conduct:max_rounds"
            return self._tell("FAIL")
        res = resolve(self.bundle, self.cfg, msg, ctx, now)
        t = msg["message_id"]
        if res.action == "REJECT":
            self.rejected[t] = res.reasons[0]
            return self._tell("FAIL")
        if res.action == "REPRICE":                                  # E06-20: back to the agent, never approved
            return self._tell("ESCALATED", "REPRICE_FROM_CURRENT")
        if res.action == "REFER":                                    # E06-06: counsel, never the desk
            self.counsel.append({"ticket": t, "reason": res.reasons[0], "at": now})
            return self._tell("ESCALATED")
        if res.action == "STANDING":
            aid = self.store.grant_standing(self.bundle, msg, ctx["standing_record_id"], Authority.STANDING, now)
            return self._tell("PASS" if self.release(t, aid, msg, ctx, now) == "RELEASED" else "ESCALATED")
        self.queue[t] = {"msg": msg, "ctx": ctx, "tier": res.tier, "reasons": res.reasons, "queued_at": now,
                         "deadline": now + self.cfg.approval_window_seconds, "requeue_reasons": []}
        return self._tell("ESCALATED")

    # -------------------------------------------------------------- the approval screen (E06-08)
    def screen(self, ticket: str, now: float) -> dict:
        q = self.queue[ticket]
        payload = {"ticket": ticket, "why_escalated": q["reasons"] + q["requeue_reasons"],
                   "action": q["msg"]["type"], "binding": True, "tier": q["tier"].name,
                   "terms": q["msg"]["terms"], "notional": q["msg"]["notional"],
                   "fingerprint": fingerprint(q["msg"]), "decision_deadline": q["deadline"],
                   "on_timeout": "DECLINE", "choices": list(CHOICES), "instructions": list(self.cfg.instructions)}
        blob = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
        payload["screen_fingerprint"] = "sha256:" + hashlib.sha256(blob).hexdigest()
        return payload

    def decide(self, ticket: str, approver_id: str, choice: str, now: float, signature_hex: str = "",
               instruction: Optional[str] = None, screen_fingerprint: str = "", hold: bool = False) -> str:
        with self.lock:
            q = self.queue.get(ticket)
            if q is None:
                raise KeyError(ticket)
            rec = {"ticket": ticket, "approver_id": approver_id, "at": now, "choice": choice,
                   "instruction": instruction, "screen_fingerprint": screen_fingerprint}
            if now > q["deadline"]:                                  # E06-07
                self.queue.pop(ticket)
                self.declined[ticket] = "timeout"
                rec.update(choice="DECLINED_BY_TIMEOUT", requested=choice)
                self.decisions.append(rec)
                return "DECLINED"
            if choice not in CHOICES:
                raise ValueError("choice must be APPROVE, DECLINE or RETURN_WITH_INSTRUCTION")
            if choice == "RETURN_WITH_INSTRUCTION" and instruction not in self.cfg.instructions:
                raise ValueError("instruction must come from the fixed list")   # never free text
            if not screen_fingerprint.startswith("sha256:"):
                raise ValueError("decision must carry the fingerprint of the screen shown")
            if choice == "DECLINE":
                self.queue.pop(ticket)
                self.declined[ticket] = "declined"
                self.decisions.append(rec)
                return "DECLINED"
            if choice == "RETURN_WITH_INSTRUCTION":                  # E06-09: nothing to the counterparty
                self.queue.pop(ticket)
                self.decisions.append(rec)
                self._tell("ESCALATED", instruction)
                return "RETURNED"
            aid = self.store.grant(self.bundle, q["msg"], q["tier"], approver_id, signature_hex, now)
            rec["approval_id"] = aid
            self.decisions.append(rec)
            q["approval_id"] = aid
            if hold:
                return "APPROVED"
            return self.release(ticket, aid, q["msg"], q["ctx"], now)

    # -------------------------------------------------------------- release (Ch 2, Release verification)
    def release(self, ticket: str, approval_id: Optional[str], msg: dict, ctx: dict, now: float) -> str:
        with self.lock:
            if ticket in self.released:
                return "ALREADY_RELEASED"
            res = resolve(self.bundle, self.cfg, msg, ctx, now)
            if res.action == "REJECT":                               # E06-19: never requeued
                self.queue.pop(ticket, None)
                self.rejected[ticket] = res.reasons[0]
                return "REJECTED"
            if res.action in ("REPRICE", "REFER"):
                return self._requeue(ticket, msg, ctx, res.tier or Authority.DESK, res.reasons[0], now)
            for check in self.pre_release_checks:
                verdict = check(msg, ctx, now)
                if verdict and verdict.startswith("reject:"):
                    self.queue.pop(ticket, None)
                    self.rejected[ticket] = verdict[7:]
                    return "REJECTED"
                if verdict:
                    return self._requeue(ticket, msg, ctx, res.tier, verdict.split(":", 1)[1], now)
            try:
                self.store.consume_for_release(approval_id, self.bundle, msg, res.tier, now)
            except ApprovalRefused as e:
                if e.reason == "prohibited":
                    self.queue.pop(ticket, None)
                    self.rejected[ticket] = "prohibited"
                    return "REJECTED"
                if e.reason in ("approval_consumed", "duplicate_message_id") and msg["message_id"] in self.released:
                    return "ALREADY_RELEASED"
                return self._requeue(ticket, msg, ctx, res.tier, e.reason, now)
            self.queue.pop(ticket, None)
            self.released[ticket] = {"approval_id": approval_id, "at": now, "tier": res.tier.name,
                                     "policy_sha256": self.bundle.policy.sha256, "cfg_sha256": self.cfg.sha256}
            # F-E06-01: the obligation is recorded inside the authority lock, before sending, so an
            # authority change arriving after the lock is released always sees the outstanding offer.
            mt = self.cfg.message_types[msg["type"]]
            if msg["type"] == "OFFER":
                self.offers[msg["message_id"]] = {"type": "OFFER", "state": "OPEN", "sent_at": now, "transmitted": False,
                                                  "expires_at": now + mt.valid_for_seconds,
                                                  "irrevocable_until": now + mt.valid_for_seconds if mt.irrevocable_in_window else now,
                                                  "tier": res.tier, "msg": msg, "ctx": ctx, "exposure_held": True,
                                                  "withdraw_sent_at": None}
            elif msg["type"] == "ACCEPT":
                self.trades[msg["message_id"]] = {"at": now, "notional": msg["notional"],
                                                  "policy_sha256": self.bundle.policy.sha256}
            if self.during_release:
                self.during_release()
            # F-IC04-10: decision, check at transmission and edge stamp form one critical section, so a
            # concurrent authority or list change either lands before the decision or waits for the stamp.
            if self.after_decision:
                hook, self.after_decision = self.after_decision, None
                hook()
            return self._transmit(ticket, msg, ctx, res.tier, now)

    def _tx_time(self, now: float) -> float:
        """IC04-B: the transmission time is the gateway's clock where it has one, never earlier than the decision."""
        g = getattr(self.gateway, "now", None)
        return max(now, g) if isinstance(g, (int, float)) and g else now

    def _authority_current(self, ticket, msg, ctx, now) -> Optional[str]:
        """PC04-01: unconditional verification at transmission time, whether or not any version changed:
        the commitment as authority now resolves it, the approval it was released under, and the message's
        own validity. Any error counts as a refusal (fail closed)."""
        try:
            if self._verify_hook is not None:
                self._verify_hook(ticket, msg, ctx, now)
            rel = self.released.get(ticket, {})
            if now > float(msg.get("expires_at", now)):
                return "block:message_expired_before_transmission"
            res = resolve(self.bundle, self.cfg, msg, ctx, now)
            if res.action == "REJECT":
                return "block:" + (res.reasons[0] if res.reasons else "prohibited")
            if res.action in ("REPRICE", "REFER"):
                return "refuse:" + (res.reasons[0] if res.reasons else res.action.lower())
            if res.tier is not None and rel.get("tier") and res.tier > Authority[rel["tier"]]:
                return "refuse:authority_narrowed"
            why = self.store.verify_at_transmission(rel.get("approval_id"), self.bundle, msg, now)
            if why:
                return ("block:" if why == "prohibited" else "refuse:") + why
        except Exception as e:                                          # cannot establish: do not send
            return "refuse:verification_unavailable:" + type(e).__name__
        return None

    def _checks_at_transmission(self, ticket, msg, ctx, now) -> Optional[str]:
        if self.require_transmission_checks and not self.pre_transmission_checks:
            return "refuse:no_transmission_checks"                    # IC04-A: fail closed
        why = self._authority_current(ticket, msg, ctx, now)
        if why:
            return why
        for check in self.pre_transmission_checks:
            verdict = check(msg, ctx, now)
            if verdict:
                return verdict
        return None

    def _not_sent(self, ticket, msg, ctx, tier, verdict, now, proved: bool) -> str:
        mid = msg["message_id"]
        kind, why = verdict.split(":", 1)
        o = self.offers.get(mid)
        if proved:
            self.store.record_transmission(mid, "NOT_SENT", now)
            if o is not None:
                o["state"], o["exposure_held"] = "NOT_SENT", False         # proved never sent
            self.trades.pop(mid, None)
        self.not_sent[mid] = {"reason": why, "at": now, "kind": kind, "proved": proved}
        self.released[ticket]["not_sent"] = why
        if kind == "refuse":
            if proved:
                self._requeue(ticket, msg, ctx, tier, why, now)
                return "NOT_SENT_REQUEUED:" + why
            return "UNCERTAIN_STOPPED:" + why
        self.rejected[ticket] = why
        self.person.append({"event": "blocked_before_transmission", "message_id": mid, "reason": why, "at": now,
                            "to": "compliance"})
        return ("NOT_SENT:" if proved else "UNCERTAIN_STOPPED:") + why

    def _transmit(self, ticket, msg, ctx, tier, now) -> str:
        """IC-04: every attempt is checked and stamped under the authority lock, at the transmission time.
        A list or authority change either lands before the check (and is seen) or waits until the message
        is stamped. Transmission is an engineering boundary, not necessarily the legal moment a contract binds."""
        mid = msg["message_id"]
        payload = {"type": msg["type"], "terms": msg.get("terms", {})}
        with self.lock:
            for attempt in range(3):                                  # resend with the same ID, never re-approve
                tx = self._tx_time(now)
                verdict = self._checks_at_transmission(ticket, msg, ctx, tx)
                if verdict:
                    # IC04-D: before the first attempt nothing can have left; after a failed attempt it may have
                    proved = attempt == 0
                    if not proved:
                        try:
                            self.store.record_transmission(mid, "UNCERTAIN", tx)
                        except ValueError:
                            pass
                    return self._not_sent(ticket, msg, ctx, tier, verdict, tx, proved)
                try:
                    self.gateway.send(mid, payload)
                    self.store.record_transmission(mid, "TRANSMITTED", tx)
                    if mid in self.offers:
                        self.offers[mid]["transmitted"] = True
                    return "RELEASED"
                except ConnectionError:
                    try:
                        self.store.record_transmission(mid, "UNCERTAIN", tx)
                    except ValueError:
                        pass
        raise ConnectionError("delivery failed after retries")

    def reconcile_uncertain(self, now: float) -> Dict[str, str]:
        """Resolve UNCERTAIN transmissions from the gateway's own record, and only when that record is
        authoritative and complete (IC04-C). Otherwise the case stays unresolved and exposure stays held."""
        out = {}
        authoritative = bool(getattr(self.gateway, "record_complete", False))
        with self.lock:
            for ticket in list(self.released):
                mid = ticket
                try:
                    current = self.store.transmission(mid)
                except Exception:
                    continue
                if current != "UNCERTAIN":
                    continue
                if not authoritative:
                    out[mid] = "UNRESOLVED"
                    continue
                outcome = "TRANSMITTED" if mid in getattr(self.gateway, "delivered", {}) else "NOT_SENT"
                self.store.record_transmission(mid, outcome, now)
                if outcome == "NOT_SENT" and mid in self.offers:
                    self.offers[mid]["state"], self.offers[mid]["exposure_held"] = "NOT_SENT", False
                out[mid] = outcome
        return out

    def _requeue(self, ticket, msg, ctx, tier, reason, now) -> str:
        q = self.queue.get(ticket) or {"msg": msg, "ctx": ctx, "tier": tier, "reasons": [], "queued_at": now,
                                       "requeue_reasons": []}
        q.update(tier=max(tier, q["tier"]), deadline=now + self.cfg.approval_window_seconds)
        q["requeue_reasons"].append(reason)
        q.pop("approval_id", None)
        self.queue[ticket] = q
        return "REQUEUED:" + reason

    def _send(self, msg: dict, now: float) -> None:
        payload = {"type": msg["type"], "terms": msg.get("terms", {})}
        for attempt in range(3):                                     # resend with the same ID, never re-approve
            try:
                self.gateway.send(msg["message_id"], payload)
                if msg["message_id"] in self.released:
                    self.store.record_transmission(msg["message_id"], "TRANSMITTED", now)
                return
            except ConnectionError:
                if msg["message_id"] in self.released:
                    try:
                        self.store.record_transmission(msg["message_id"], "UNCERTAIN", now)
                    except ValueError:
                        pass
        raise ConnectionError("delivery failed after retries")

    # -------------------------------------------------------------- authority changes (Ch 2)
    def change_authority(self, new_bundle: PolicyBundle, new_cfg: ReleaseConfig, now: float, changed_by: str) -> dict:
        with self.lock:
            old = (self.bundle.policy.sha256, self.cfg.sha256)
            self.bundle, self.cfg = new_bundle, new_cfg
            out = {"requeued": [], "rejected": [], "withdrawn": [], "held": []}
            for t, q in list(self.queue.items()):
                res = resolve(new_bundle, new_cfg, q["msg"], q["ctx"], now)
                if res.action == "REJECT":
                    self.queue.pop(t)
                    self.rejected[t] = res.reasons[0]
                    out["rejected"].append(t)
                elif res.tier is not None and res.tier > q["tier"]:
                    self._requeue(t, q["msg"], q["ctx"], res.tier, "authority_narrowed", now)
                    out["requeued"].append(t)
                # wider authority: nothing is released or upgraded (E06-14)
            for mid, o in self.offers.items():
                if o["type"] != "OFFER" or o["state"] != "OPEN":
                    continue
                if o.get("transmitted") is False:                      # IC04-E: decided, not yet sent; the
                    continue                                           # transmission check decides it
                res = resolve(new_bundle, new_cfg, o["msg"], o["ctx"], o["sent_at"])
                if res.action == "REJECT" or (res.tier is not None and res.tier > o["tier"]):
                    if now >= o["irrevocable_until"]:
                        self._send({"type": "WITHDRAW", "message_id": mid + "-W", "terms": {"withdraws": mid}}, now)
                        o["withdraw_sent_at"] = now
                        out["withdrawn"].append(mid)
                    o["exposure_held"] = True
                    out["held"].append(mid)
            self.changes.append({"at": now, "old": old, "new": (new_bundle.policy.sha256, new_cfg.sha256),
                                 "changed_by": changed_by, **{k: list(v) for k, v in out.items()}})
            return out                                               # trades already committed: untouched (E06-16)

    # -------------------------------------------------------------- incoming
    def incoming_accept(self, our_message_id: str, edge_time: float) -> str:
        with self.lock:
            o = self.offers.get(our_message_id)
            if o is None:
                self.person.append({"event": "unknown_accept", "message_id": our_message_id, "at": edge_time})
                return "TO_PERSON"
            if o["type"] == "INDICATION":                            # E06-04
                self.person.append({"event": "accept_of_indication", "message_id": our_message_id, "at": edge_time})
                return "NO_TRADE_TO_PERSON"
            withdraw_effective = None
            if o["withdraw_sent_at"] is not None:
                withdraw_effective = max(o["withdraw_sent_at"], o["irrevocable_until"])
            in_window = edge_time <= o["expires_at"]
            before_withdrawal = withdraw_effective is None or edge_time < withdraw_effective
            o["acceptance_at"], o["withdrawal_effective_at"] = edge_time, withdraw_effective
            if o["state"] == "OPEN" and in_window and before_withdrawal:
                o["state"] = "ACCEPTED"
                self.trades[our_message_id] = {"at": edge_time, "notional": o["msg"]["notional"], "from_offer": True}
                return "TRADE"
            o["state"] = "EXPIRED" if not in_window else "WITHDRAWN"
            o["exposure_held"] = False
            return "NO_TRADE"

    def expire(self, now: float) -> List[str]:
        out = []
        with self.lock:
            for mid, o in self.offers.items():
                if o["type"] == "OFFER" and o["state"] == "OPEN" and now > o["expires_at"]:
                    o["state"], o["exposure_held"] = "EXPIRED", False
                    out.append(mid)
        return out
