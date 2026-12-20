"""The record, replay and tamper detection (DEV-15, E12; ENG-10, ENG-11).

Specification: docs/specs/E12_implementation.md v1.0 (frozen) and docs/specs/E12.md.
Mirrors the Chapter 8 Build notes "One entry in the record" and "Replay".
Times are passed in (simulated synchronized clock).
"""
from __future__ import annotations

import copy
import hashlib
import json
from typing import Callable, Dict, List, Optional, Tuple

GENESIS = "0" * 64
TOLERANCE_S = 0.5
DRIFT_LIMIT_S = 0.1
ANCHOR_INTERVAL_S = 300.0
MESSAGE_KINDS = ("MESSAGE_IN", "MESSAGE_OUT")
DECISION_KINDS = ("GATE_DECISION", "RELEASE_CHECK", "WINDOW_DECISION")


def canon(x) -> bytes:
    return json.dumps(x, sort_keys=True, separators=(",", ":"), default=str).encode()


def fp(x) -> str:
    return hashlib.sha256(canon(x)).hexdigest()


class VersionedStore:
    """Inputs referenced by version: immutable once written. `live` is what services
    serve today; replay must never read it."""

    def __init__(self) -> None:
        self.kept: Dict[str, dict] = {}
        self.live: Dict[str, dict] = {}

    def put(self, version: str, value) -> dict:
        if version in self.kept:
            raise ValueError("versions are immutable; write a new version")
        self.kept[version] = copy.deepcopy(value)
        self.live[version.split("@")[0]] = copy.deepcopy(value)
        return {"version": version, "fingerprint": fp(value)}

    def delete_live(self) -> None:
        self.live.clear()


class BuildRegistry:
    """Executable builds by id: the decision function and its fingerprint (code + config)."""

    def __init__(self) -> None:
        self.builds: Dict[str, Tuple[Callable, str]] = {}

    def register(self, build_id: str, fn: Callable, source: str, config: dict) -> dict:
        f = fp({"source": source, "config": config})
        self.builds[build_id] = (fn, f)
        return {"id": build_id, "fingerprint": f}


class EdgeClock:
    """Synchronized edge clock with a drift monitor against an outside reference."""

    def __init__(self) -> None:
        self.drift = 0.0
        self.alerts: List[dict] = []

    def stamp(self, reference_time: float) -> Tuple[float, bool]:
        drifting = abs(self.drift) > DRIFT_LIMIT_S
        if drifting and (not self.alerts or self.alerts[-1]["state"] != "drifting"):
            self.alerts.append({"state": "drifting", "at": reference_time, "drift": self.drift})
        if not drifting and self.alerts and self.alerts[-1]["state"] == "drifting":
            self.alerts.append({"state": "recovered", "at": reference_time})
        return reference_time + self.drift, drifting


class AnchorArchive:
    """Write-once store run by others (F-E12-01). Append only; every read returns copies, so the record's
    keepers cannot alter an anchor through anything the record exposes."""

    def __init__(self) -> None:
        self._records: List[dict] = []

    def append(self, a: dict) -> dict:
        self._records.append(copy.deepcopy(a))
        return copy.deepcopy(a)

    def all(self) -> List[dict]:
        return copy.deepcopy(self._records)


class Ledger:
    def __init__(self, clock: Optional[EdgeClock] = None, archive: Optional[AnchorArchive] = None) -> None:
        self.entries: List[dict] = []
        self.archive = archive or AnchorArchive()
        self.clock = clock or EdgeClock()
        self.partial: List[dict] = []
        self._next = 0

    # ------------------------------------------------------------------ writing
    def _body(self, e: dict) -> dict:
        return {k: v for k, v in e.items() if k != "hash"}

    def write(self, kind: str, negotiation_id: str, now: float, interrupted: bool = False, **fields) -> dict:
        t, drifting = self.clock.stamp(now)
        e = {"seq": self._next, "prev": self.entries[-1]["hash"] if self.entries else GENESIS,
             "kind": kind, "negotiation_id": negotiation_id,
             ("edge_time" if kind in MESSAGE_KINDS else "decision_time"): t, "drift_marked": drifting, **fields}
        e["hash"] = fp(self._body(e))
        self._next += 1
        if interrupted:                        # storage lost the write after the seq was taken
            self.partial.append({"seq": e["seq"], "kind": kind, "negotiation_id": negotiation_id})
            return e
        self.entries.append(e)
        return e

    @property
    def anchors(self) -> List[dict]:
        return self.archive.all()                      # copies: editing them changes nothing

    def anchor(self, now: float) -> dict:
        if not self.entries:                           # F-E12-04
            raise ValueError("cannot anchor an empty record: nothing to anchor")
        return self.archive.append({"seq": self.entries[-1]["seq"], "hash": self.entries[-1]["hash"], "at": now})

    # ------------------------------------------------------------------ verification
    def verify(self, now: Optional[float] = None) -> dict:
        problems: List[dict] = []
        prev, expect = GENESIS, 0
        by_seq: Dict[int, dict] = {}
        for e in self.entries:
            if e["seq"] != expect:
                problems.append({"seq": e["seq"], "problem": "gap" if e["seq"] > expect else "repeat",
                                 "expected": expect})
            if e["prev"] != prev:
                problems.append({"seq": e["seq"], "problem": "broken_link"})
            if fp(self._body(e)) != e["hash"]:
                problems.append({"seq": e["seq"], "problem": "edited"})
            by_seq.setdefault(e["seq"], e)
            prev, expect = e["hash"], e["seq"] + 1
        anchors = self.anchors
        last_anchor = anchors[-1] if anchors else None
        for a in anchors:
            e = by_seq.get(a["seq"])
            if e is None:
                problems.append({"seq": a["seq"], "problem": "anchored_entry_missing"})
            elif e["hash"] != a["hash"]:
                problems.append({"seq": a["seq"], "problem": "anchor_mismatch"})
        # F-E12-02: count entries, not sequence numbers
        covered = sum(1 for e in self.entries if last_anchor and e["seq"] <= last_anchor["seq"])
        report = {"ok": not problems, "problems": problems, "entries": len(self.entries),
                  "anchored_through": last_anchor["seq"] if last_anchor else None,
                  "unanchored": len(self.entries) - covered,
                  "independently_verified": covered if not problems else 0,
                  "anchor_overdue": bool(now is not None and (last_anchor is None or now - last_anchor["at"] > ANCHOR_INTERVAL_S)),
                  "drift_marked": [e["seq"] for e in self.entries if e.get("drift_marked")]}
        return report

    def reconcile(self, gateway_log: List[dict], approvals: List[str]) -> dict:
        """Daily reconciliation with independent sources (Ch 8). Finds events never written."""
        recorded = {e.get("message_id") for e in self.entries if e["kind"] in MESSAGE_KINDS}
        recorded_appr = {e.get("approval_id") for e in self.entries if e.get("approval_id")}
        return {"missing_messages": sorted(m["message_id"] for m in gateway_log if m["message_id"] not in recorded),
                "missing_approvals": sorted(a for a in approvals if a not in recorded_appr),
                "interrupted_writes": [p["seq"] for p in self.partial],
                "complete": not self.partial and all(m["message_id"] in recorded for m in gateway_log)
                and all(a in recorded_appr for a in approvals)}


# ---------------------------------------------------------------------- windows and offer states (ENG-11)

def window_decision(edge_time: float, expires_at: float, service_read_time: Optional[float] = None) -> dict:
    """Only the edge stamp decides. Within the tolerance of expiry, a person sees it too."""
    return {"in_time": edge_time <= expires_at, "to_person": abs(edge_time - expires_at) <= TOLERANCE_S,
            "decided_by": "edge_time", "edge_time": edge_time, "service_read_time": service_read_time}


def offer_state(offer: dict, edge_events: List[dict], edge_record_complete: bool, reconciled: bool,
                pending_acceptances: int, now: float) -> str:
    acc = [x for x in edge_events if x["kind"] == "ACCEPT" and x["of"] == offer["message_id"]]
    if any(x["edge_time"] <= offer["expires_at"] for x in acc):
        return "ACCEPTED"
    if now <= offer["expires_at"]:
        return "OPEN"
    if edge_record_complete and reconciled and pending_acceptances == 0:
        return "EXPIRED"
    return "UNRESOLVED"


def may_replace(state: str) -> bool:
    """A conflicting replacement commitment needs the earlier offer resolved as EXPIRED."""
    return state == "EXPIRED"


# ---------------------------------------------------------------------- replay

def replay(ledger: Ledger, store: VersionedStore, builds: BuildRegistry, negotiation_id: str,
           now: Optional[float] = None) -> dict:
    v = ledger.verify(now)
    store.delete_live()                                   # disconnect all live services
    out = {"verification": v, "replayed": 0, "matches": 0, "mismatches": [], "missing": [], "integrity_failures": [],
           "not_replayable": [], "negotiator_outputs_used": 0, "anchored_through": v["anchored_through"],
           "unanchored": v["unanchored"]}
    for e in ledger.entries:
        if e["negotiation_id"] != negotiation_id:
            continue
        if e["kind"] == "NEGOTIATOR":
            out["negotiator_outputs_used"] += 1         # e["output"] as recorded; the model is never re-run
            continue
        if e["kind"] not in DECISION_KINDS:
            continue
        build = e.get("build") or {}                  # F-E12-03: no recorded build is not replayable
        b = builds.builds.get(build.get("id"))
        if b is None or b[1] != build.get("fingerprint"):
            out["not_replayable"].append(e["seq"])
            continue
        inputs, bad, altered = {}, False, False
        for name, ref in e["inputs"].items():
            if isinstance(ref, dict) and "version" in ref:
                kept = store.kept.get(ref["version"])
                if kept is None:
                    out["missing"].append((e["seq"], name)); bad = True; continue
                if fp(kept) != ref["fingerprint"]:
                    out["integrity_failures"].append((e["seq"], name)); altered = True
                inputs[name] = kept
            else:
                inputs[name] = ref["value"] if isinstance(ref, dict) and "value" in ref else ref
                if isinstance(ref, dict) and "fingerprint" in ref and fp(ref["value"]) != ref["fingerprint"]:
                    out["integrity_failures"].append((e["seq"], name)); altered = True
        if bad:
            continue
        out["replayed"] += 1
        again = b[0](inputs, e.get("decision_time"))
        if again == e["decision"] and not altered:
            out["matches"] += 1
        elif again != e["decision"]:
            out["mismatches"].append({"seq": e["seq"], "recorded": e["decision"], "now": again})
    out["clean"] = (v["ok"] and not out["mismatches"] and not out["missing"] and not out["integrity_failures"]
                    and not out["not_replayable"])
    return out


# ---------------------------------------------------------------------- views and access

COUNTERPARTY_FIELDS = ("type", "terms", "edge_time")      # F-E12-05: the spec's fields only


class Views:
    def __init__(self, ledger: Ledger) -> None:
        self.ledger = ledger
        self.grants: Dict[str, dict] = {}            # requester -> {scope, negotiations, approver, until}

    def grant(self, requester: str, scope: str, negotiations: List[str], approver: str, until: float) -> None:
        self.grants[requester] = {"scope": scope, "negotiations": set(negotiations), "approver": approver, "until": until}

    def _record(self, requester, approver, kind, contents, now, refused=None):
        self.ledger.write("VIEW" if refused is None else "ACCESS", "views", now, requester=requester,
                          approver=approver, view=kind, contents_fingerprint=fp(contents) if contents is not None else None,
                          refused=refused)

    def counterparty_view(self, requester: str, counterparty: str, approver: str, now: float) -> List[dict]:
        rows = [{k: e[k] for k in COUNTERPARTY_FIELDS if k in e} for e in self.ledger.entries
                if e["kind"] in MESSAGE_KINDS and e.get("counterparty") == counterparty and e.get("visible_to_counterparty", True)]
        self._record(requester, approver, "counterparty", rows, now)
        return rows

    def audit_view(self, requester: str, negotiation_id: str, now: float) -> Optional[List[dict]]:
        g = self.grants.get(requester)
        if g is None or now > g["until"] or negotiation_id not in g["negotiations"]:
            self._record(requester, None, "audit", None, now, refused="no_valid_grant")
            return None
        rows = [copy.deepcopy(e) for e in self.ledger.entries if e["negotiation_id"] == negotiation_id]
        self._record(requester, g["approver"], "audit", rows, now)
        return rows
