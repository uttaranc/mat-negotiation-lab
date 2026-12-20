"""Exposure service: check and reserve, look-through, allocations (DEV-17, E07; Aggregate Exposure Rule).

Specification: docs/specs/E07_implementation.md v1.0 (frozen) and docs/specs/E07.md.
Mirrors the Chapter 10 Build notes "Check and reserve" and "Measuring what a trade holds".
Money is exact Decimal. Times are passed in (simulated clock).
"""
from __future__ import annotations

import threading
from decimal import Decimal
from typing import Dict, List, Optional

from matlab.ledger import Ledger, fp, offer_state

D = Decimal
ZERO = D("0")
SHARED = "shared"


class Limit:
    def __init__(self, limit_id: str, allowed, measure: str) -> None:
        self.id, self.allowed, self.measure = limit_id, D(str(allowed)), measure
        self.confirmed = ZERO
        self.reserved: Dict[str, D] = {}        # bucket -> reserved
        self.confirmed_by: Dict[str, D] = {}    # bucket -> confirmed
        self.alloc: Dict[str, D] = {}           # owner -> fixed share
        self.held_back = ZERO                    # shared pool part kept for client orders
        self.lock = threading.Lock()

    def used(self) -> D:
        return self.confirmed + sum(self.reserved.values(), ZERO)

    def bucket_used(self, b: str) -> D:
        return self.reserved.get(b, ZERO) + self.confirmed_by.get(b, ZERO)

    def in_breach(self) -> bool:
        return self.confirmed > self.allowed

    def spill(self) -> D:
        """Use not covered by an owner's own allocation counts against the shared pool."""
        return self.used() - sum((min(self.bucket_used(o), a) for o, a in self.alloc.items()), ZERO)

    def set_position(self, amount) -> None:
        self.confirmed += D(str(amount))
        self.confirmed_by["_position"] = self.confirmed_by.get("_position", ZERO) + D(str(amount))


class HoldingsSource:
    """Verified, versioned fund holdings."""

    def __init__(self, max_age_s: float = 2 * 86400, nav_tolerance=D("0.005")) -> None:
        self.funds: Dict[str, dict] = {}
        self.max_age_s, self.tol = max_age_s, D(str(nav_tolerance))

    def publish(self, fund: str, version: str, as_of: float, nav_per_unit_value, holdings: List[dict]) -> None:
        self.funds[fund] = {"version": version, "as_of": as_of, "value": D(str(nav_per_unit_value)), "holdings": holdings}

    def usable(self, fund: str, now: float) -> Optional[dict]:
        f = self.funds.get(fund)
        if f is None or now - f["as_of"] > self.max_age_s:
            return None
        if abs(sum((D(str(h["weight"])) for h in f["holdings"]), ZERO) - D("1")) > self.tol:
            return None
        # F-AUD-01: the holdings must reconcile with the fund's published value, not only have weights summing to one
        if not f["holdings"] or any("value" not in h for h in f["holdings"]) or f["value"] <= 0:
            return None
        if abs(sum((D(str(h["value"])) for h in f["holdings"]), ZERO) - f["value"]) > self.tol * f["value"]:
            return None
        return f


class ExposureService:
    def __init__(self, limits: List[Limit], ledger: Optional[Ledger] = None, holdings: Optional[HoldingsSource] = None,
                 risk_authority: Optional[Dict[str, List[str]]] = None, rates: Optional[dict] = None) -> None:
        self.limits = {l.id: l for l in limits}
        self.ledger = ledger or Ledger()
        self.holdings = holdings or HoldingsSource()
        self.risk_authority = risk_authority or {}            # person -> limit ids they may change
        self.rates = {"capital": D("0.08"), "counterparty": D("0.10"), **(rates or {})}
        self.limits_version = 1
        self.limits_lock = threading.Lock()
        self.seen: Dict[str, dict] = {}
        self.ids_lock = threading.Lock()
        self.reservations: Dict[str, dict] = {}
        self.journal: List[dict] = []                         # durable storage
        self.breaches: List[dict] = []                        # never overwritten
        self.limit_history: List[dict] = []
        self.alerts: List[dict] = []
        self.available = True
        self.approved_methods = set()                        # conservative methods approved by risk
        self.breach_policy_approvals = set()                 # request ids approved under the breach policy
        self.crash_at: Optional[str] = None                  # fault injection for E07-21
        self._n = 0
        self.rec_lock = threading.Lock()

    def _rec(self, *a, **k):
        with self.rec_lock:                                 # the record is written one entry at a time
            return self.ledger.write(*a, **k)

    # ---------------------------------------------------------------- look-through, each limit by its own measure
    def look_through(self, trade: dict, now: float, assessment: Optional[dict] = None) -> Optional[Dict[str, D]]:
        sign = D("1") if trade["side"] == "BUY" else D("-1")
        notional = D(str(trade["notional"]))
        lines = []                                             # (sector, name, issuer, signed market value)
        if trade["kind"] == "SINGLE":
            lines.append((trade["sector"], trade["name"], trade.get("issuer", trade["name"]), sign * notional))
        elif trade["kind"] == "BASKET":
            for c in trade["constituents"]:
                lines.append((c["sector"], c["name"], c.get("issuer", c["name"]), sign * D(str(c["notional"]))))
        elif trade["kind"] == "FUND":
            f = self.holdings.usable(trade["fund"], now)
            if f is None:
                if not assessment or assessment.get("method") not in self.approved_methods:
                    return None
                for s in assessment["plausible_sectors"]:      # counted in full against every plausible sector
                    lines.append((s, None, None, sign * notional))
            else:
                trade["holdings_version"] = f["version"]
                for h in f["holdings"]:
                    lines.append((h["sector"], h["name"], h.get("issuer", h["name"]), sign * notional * D(str(h["weight"]))))
        x: Dict[str, D] = {}

        def add(lid, v):
            if lid in self.limits:
                x[lid] = x.get(lid, ZERO) + v
        for sector, name, issuer, mv in lines:
            add(f"sector:{sector}", mv)
            if name:
                add(f"name:{name}", mv)
            if issuer and issuer != name:
                add(f"issuer:{issuer}", mv)
        add("gross", notional)
        add("capital", notional * self.rates["capital"])
        add(f"counterparty:{trade['counterparty']}", notional * self.rates["counterparty"])
        return x

    # ---------------------------------------------------------------- reserve
    def _capacity(self, l: Limit, bucket: str, client_order: bool) -> D:
        """Room this owner may use: its own allocation plus the shared pool."""
        shared_size = l.allowed - sum(l.alloc.values(), ZERO) - (ZERO if client_order else l.held_back)
        shared_room = shared_size - l.spill()
        own_room = l.alloc.get(bucket, ZERO) - l.bucket_used(bucket)
        return max(own_room, ZERO) + shared_room

    def reserve(self, request: dict, now: float) -> dict:
        if not self.available:
            return self._decide(request, "UNAVAILABLE", now)
        rid, owner, auth = request["request_id"], request["owner"], request["authenticated_owner"]
        terms_fp = fp(request["terms"])
        with self.ids_lock:                                 # identifier check is part of the same step
            prior = self.seen.get(rid)
            if prior is not None:
                if not (prior["auth"] == auth and prior["owner"] == owner and prior["terms_fp"] == terms_fp):
                    return self._decide(request, "REFUSED", now, reason="reused id")
                waiter = prior                               # same request: the earlier result, once it exists
            else:
                waiter = None
                pending = {"auth": auth, "owner": owner, "terms_fp": terms_fp, "result": None, "event": threading.Event()}
                self.seen[rid] = pending
        if waiter is not None:
            waiter["event"].wait()
            return waiter["result"]
        try:
            res = self._reserve_locked(request, terms_fp, now)
        except Exception:
            with self.ids_lock:
                self.seen.pop(rid, None)
            pending["event"].set()
            raise
        pending["result"] = res
        pending["event"].set()
        return res

    def _reserve_locked(self, request: dict, terms_fp: str, now: float) -> dict:
        if auth_mismatch(request):
            return self._decide(request, "REFUSED", now, reason="owner not authenticated")
        x = self.look_through(dict(request["trade"]), now, request.get("assessment"))
        if x is None:
            return self._decide(request, "REFUSED", now, reason="holdings missing, stale or unreconciled")
        bucket = request["owner"]["agent"]
        touched = sorted(x)
        with self.limits_lock:
            for lid in touched:
                self.limits[lid].lock.acquire()
            try:
                for lid in touched:
                    l, change = self.limits[lid], x[lid]
                    if change > 0 and change > self._capacity(l, bucket, request.get("client_order", False)):
                        return self._decide(request, "REFUSED", now, reason="limit", limit=lid)
                    if change < 0 and l.in_breach() and request["request_id"] not in self.breach_policy_approvals:
                        return self._decide(request, "REFUSED", now, reason="breach policy required", limit=lid)
                amounts = {lid: max(x[lid], ZERO) for lid in touched}
                pending_reductions = {lid: x[lid] for lid in touched if x[lid] < 0}
                self._n += 1
                res_id = f"RSV-{self._n:05d}"
                rsv = {"id": res_id, "owner": request["owner"], "auth": request["authenticated_owner"],
                       "terms_fp": terms_fp, "limits_version": self.limits_version, "amounts": amounts,
                       "reductions": pending_reductions, "bucket": bucket, "state": "RESERVED", "used": False,
                       "request_id": request["request_id"]}
                self._commit(rsv, request, now)
                return {"status": "RESERVED", "reservation_id": res_id}
            finally:
                for lid in reversed(touched):
                    self.limits[lid].lock.release()

    def _commit(self, rsv: dict, request: dict, now: float) -> None:
        """Durable journal entry, in-memory reservation and decision record together, or repaired on recovery."""
        self.journal.append({"op": "RESERVE", "rsv": _copy(rsv), "committed": False})
        if self.crash_at == "after_intent":
            raise Crash("interrupted after intent")
        self.journal[-1]["committed"] = True
        if self.crash_at == "after_commit":
            raise Crash("interrupted after commit, before record")
        self._apply(rsv)
        self._decide(request, "RESERVED", now, reservation_id=rsv["id"], amounts={k: str(v) for k, v in rsv["amounts"].items()})

    def _apply(self, rsv: dict) -> None:
        self.reservations[rsv["id"]] = rsv
        for lid, v in rsv["amounts"].items():
            l = self.limits[lid]
            l.reserved[rsv["bucket"]] = l.reserved.get(rsv["bucket"], ZERO) + v

    def _decide(self, request, status, now, **extra) -> dict:
        res = {"status": status, **{k: v for k, v in extra.items() if k in ("reason", "limit", "reservation_id")}}
        self._rec("EXPOSURE_DECISION", request["owner"].get("proposal", "-"), now,
                          request_id=request["request_id"], owner=request["owner"], status=status,
                          terms_fingerprint=fp(request["terms"]), limits_version=self.limits_version,
                          **{k: v for k, v in extra.items()})
        return res

    # ---------------------------------------------------------------- lifecycle
    def _move(self, rsv, lid, amount, to_confirmed: bool):
        l = self.limits[lid]
        l.reserved[rsv["bucket"]] -= amount
        if to_confirmed:
            l.confirmed += amount
            l.confirmed_by[rsv["bucket"]] = l.confirmed_by.get(rsv["bucket"], ZERO) + amount
        rsv["amounts"][lid] -= amount

    def accept(self, res_id: str, now: float, fraction=D("1")) -> None:
        rsv = self.reservations[res_id]
        if rsv["state"] not in ("RESERVED", "PARTIAL"):
            return False                                     # never confirmed twice
        fraction = D(str(fraction))
        touched = sorted(set(rsv["amounts"]) | set(rsv["reductions"]))
        with self.limits_lock:
            for lid in touched:
                self.limits[lid].lock.acquire()
            try:
                for lid in touched:
                    part = rsv["amounts"].get(lid, ZERO) * fraction if fraction < 1 else rsv["amounts"].get(lid, ZERO)
                    if part:
                        self._move(rsv, lid, part, True)
                    red = rsv["reductions"].get(lid)
                    if red:                                   # a reduction lowers the count only now
                        l = self.limits[lid]
                        l.confirmed += red * fraction
                        l.confirmed_by[rsv["bucket"]] = l.confirmed_by.get(rsv["bucket"], ZERO) + red * fraction
                        rsv["reductions"][lid] = red - red * fraction
                rsv["state"] = "CONFIRMED" if fraction == 1 else "PARTIAL"
                self.journal.append({"op": "ACCEPT", "id": res_id, "fraction": str(fraction), "committed": True})
                self._rec("EXPOSURE_DECISION", rsv["owner"].get("proposal", "-"), now, reservation_id=res_id,
                                  status=rsv["state"], fraction=str(fraction))
            finally:
                for lid in reversed(touched):
                    self.limits[lid].lock.release()
        return True

    def release(self, res_id: str, now: float, why: str, evidence: Optional[dict] = None) -> bool:
        """Release only what can be proved to have ended."""
        rsv = self.reservations[res_id]
        ok = False
        if why == "expiry" and evidence is not None:
            ok = offer_state(evidence["offer"], evidence["edge_events"], evidence["edge_record_complete"],
                             evidence["reconciled"], evidence["pending_acceptances"], now) == "EXPIRED"
        elif why == "withdrawal":
            ok = bool(evidence and evidence.get("effective"))
        elif why == "refused_before_send":
            ok = not rsv["used"]
        elif why == "proved_ended":
            ok = True
        if not ok:                                           # uncertain transmission, pending withdrawal, unreconciled
            return False
        for lid in list(rsv["amounts"]):
            with self.limits[lid].lock:
                self.limits[lid].reserved[rsv["bucket"]] -= rsv["amounts"][lid]
                rsv["amounts"][lid] = ZERO
        rsv["state"] = "RELEASED"
        self.journal.append({"op": "RELEASE", "id": res_id, "why": why, "committed": True})
        self._rec("EXPOSURE_DECISION", rsv["owner"].get("proposal", "-"), now, reservation_id=res_id,
                          status="RELEASED", why=why)
        return True

    def amend(self, res_id: str, new_request: dict, replaces: bool, now: float) -> dict:
        if not replaces:                                     # original still acceptable: reserve for both
            return self.reserve(new_request, now)
        rsv = self.reservations[res_id]
        x = self.look_through(dict(new_request["trade"]), now, new_request.get("assessment"))
        if x is None:
            return self._decide(new_request, "REFUSED", now, reason="holdings missing, stale or unreconciled")
        touched = sorted(set(x) | set(rsv["amounts"]))
        with self.limits_lock:
            for lid in touched:
                self.limits[lid].lock.acquire()
            try:
                for lid in touched:
                    delta = max(x.get(lid, ZERO), ZERO) - rsv["amounts"].get(lid, ZERO)
                    if delta > 0 and delta > self._capacity(self.limits[lid], rsv["bucket"], False):
                        return self._decide(new_request, "REFUSED", now, reason="limit", limit=lid)
                for lid in touched:
                    new = max(x.get(lid, ZERO), ZERO)
                    l = self.limits[lid]
                    l.reserved[rsv["bucket"]] = l.reserved.get(rsv["bucket"], ZERO) + new - rsv["amounts"].get(lid, ZERO)
                    rsv["amounts"][lid] = new
                rsv["terms_fp"] = fp(new_request["terms"])
                rsv["used"] = False
                self.journal.append({"op": "AMEND", "id": res_id, "rsv": _copy(rsv), "committed": True})
                return self._decide(new_request, "RESERVED", now, reservation_id=res_id)
            finally:
                for lid in reversed(touched):
                    self.limits[lid].lock.release()

    # ---------------------------------------------------------------- release check (Chapter 2)
    def verify_for_release(self, res_id: str, owner: dict, auth: str, message_terms: dict) -> Optional[str]:
        with self.limits_lock:
            rsv = self.reservations.get(res_id)
            if rsv is None:
                return "no reservation"
            if rsv["owner"] != owner or rsv["auth"] != auth:
                return "owner"
            if rsv["terms_fp"] != fp(message_terms):
                return "fingerprint"
            if rsv["state"] != "RESERVED":
                return "not valid"
            if rsv["limits_version"] != self.limits_version:
                for lid, v in rsv["amounts"].items():
                    if self.limits[lid].used() > self.limits[lid].allowed:
                        return "not valid under limits in force"
            if rsv["used"]:
                return "already used"
            rsv["used"] = True
            return None

    # ---------------------------------------------------------------- limits and marks
    def change_limit(self, person: str, limit_id: str, new_allowed, now: float, is_agent: bool = False) -> bool:
        if is_agent or limit_id not in self.risk_authority.get(person, []):
            self._rec("LIMIT_CHANGE", "limits", now, person=person, limit=limit_id, refused=True)
            return False
        with self.limits_lock:
            l = self.limits[limit_id]
            old = l.allowed
            l.allowed = D(str(new_allowed))
            self.limits_version += 1
            self.limit_history.append({"version": self.limits_version, "limit": limit_id, "old": old,
                                       "new": l.allowed, "by": person, "at": now})
            if l.used() > l.allowed:
                self._breach(limit_id, "limit lowered", now)
            self._rec("LIMIT_CHANGE", "limits", now, person=person, limit=limit_id, old=str(old),
                              new=str(l.allowed), version=self.limits_version)
        return True

    def mark(self, limit_id: str, confirmed_change, now: float) -> None:
        """Market moves or holdings changes move confirmed exposure with no commitment."""
        l = self.limits[limit_id]
        with l.lock:
            l.confirmed += D(str(confirmed_change))
            l.confirmed_by["_market"] = l.confirmed_by.get("_market", ZERO) + D(str(confirmed_change))
        if l.in_breach():
            self._breach(limit_id, "market", now)

    def _breach(self, limit_id, cause, now):
        self.breaches.append({"limit": limit_id, "cause": cause, "at": now, "used": str(self.limits[limit_id].used()),
                              "allowed": str(self.limits[limit_id].allowed)})
        self.alerts.append({"to": "risk", "limit": limit_id, "cause": cause, "at": now,
                            "response": "block additions; approved risk response"})

    # ---------------------------------------------------------------- outage and recovery
    def fail(self) -> None:
        self.available = False

    def recover(self, manual_book: "ManualOutageBook", gateway_ended: Dict[str, str], now: float) -> dict:
        """Take in manual outage commitments first, rebuild from durable storage, reconcile, release nothing
        not proved ended, then restore shared capacity."""
        taken = 0
        for t in manual_book.unreconciled():
            for lid, v in t["amounts"].items():
                l = self.limits[lid]
                l.confirmed += v
                l.confirmed_by["manual_outage"] = l.confirmed_by.get("manual_outage", ZERO) + v
            t["reconciled"] = True
            taken += 1
        rebuilt = self._rebuild()
        released = 0
        for rid, rsv in self.reservations.items():
            if rsv["state"] == "RESERVED" and gateway_ended.get(rid) == "PROVED_ENDED":
                self.release(rid, now, "proved_ended")
                released += 1
        repaired = self._repair_records(now)
        self.available = not manual_book.unreconciled()
        return {"manual_taken_in": taken, "rebuilt": rebuilt, "released": released, "records_repaired": repaired,
                "available": self.available}

    def _rebuild(self) -> int:
        """Rebuild reservations and counts from the durable journal; uncommitted intents never count."""
        for l in self.limits.values():
            l.reserved = {}
        live = {}
        for j in self.journal:
            if not j.get("committed"):
                continue
            if j["op"] == "RESERVE":
                live[j["rsv"]["id"]] = _copy(j["rsv"])
            elif j["op"] == "AMEND":
                live[j["id"]] = _copy(j["rsv"])
            elif j["op"] == "RELEASE" and j["id"] in live:
                live[j["id"]]["state"] = "RELEASED"
                live[j["id"]]["amounts"] = {k: ZERO for k in live[j["id"]]["amounts"]}
        old = self.reservations
        self.reservations = {}
        for rid, r in live.items():
            if rid in old and old[rid]["state"] in ("CONFIRMED", "PARTIAL"):
                r = old[rid]
            self.reservations[rid] = r
            for lid, v in r["amounts"].items():
                l = self.limits[lid]
                l.reserved[r["bucket"]] = l.reserved.get(r["bucket"], ZERO) + v
            ev = threading.Event(); ev.set()                 # a retry after recovery returns this reservation
            self.seen[r["request_id"]] = {"auth": r["auth"], "owner": r["owner"], "terms_fp": r["terms_fp"],
                                          "result": {"status": "RESERVED", "reservation_id": rid}, "event": ev}
        self.journal = [j for j in self.journal if j.get("committed")]
        return len(live)

    def _repair_records(self, now) -> int:
        recorded = {e.get("reservation_id") for e in self.ledger.entries if e.get("status") == "RESERVED"}
        n = 0
        for rid, r in self.reservations.items():
            if rid not in recorded:
                self._rec("EXPOSURE_DECISION", r["owner"].get("proposal", "-"), now, reservation_id=rid,
                                  status="RESERVED", request_id=r["request_id"], recovered=True)
                n += 1
        return n


class ManualOutageBook:
    """A separate, simpler record limited to the manual outage allocation. Keeps working when the service does not."""

    def __init__(self, allocation: Dict[str, D]) -> None:
        self.allocation = {k: D(str(v)) for k, v in allocation.items()}
        self.trades: List[dict] = []

    def used(self, lid) -> D:
        return sum((t["amounts"].get(lid, ZERO) for t in self.trades), ZERO)

    def commit(self, trader: str, amounts: Dict[str, D], now: float) -> bool:
        amounts = {k: D(str(v)) for k, v in amounts.items()}
        if any(lid not in self.allocation or self.used(lid) + v > self.allocation[lid] for lid, v in amounts.items()):
            return False
        self.trades.append({"trader": trader, "amounts": amounts, "at": now, "reconciled": False})
        return True

    def unreconciled(self) -> List[dict]:
        return [t for t in self.trades if not t["reconciled"]]


class Crash(Exception):
    pass


def auth_mismatch(request: dict) -> bool:
    return request["owner"]["agent"] != request["authenticated_owner"]


def _copy(x):
    if isinstance(x, dict):
        return {k: _copy(v) for k, v in x.items()}
    if isinstance(x, list):
        return [_copy(v) for v in x]
    return x
