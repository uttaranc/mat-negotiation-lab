"""Two firms, one rulebook: signed onboarding pack, matching, shared transcript (DEV-18, E13).

Specification: docs/specs/E13_implementation.md v1.0 (frozen) and docs/specs/E13.md.
Mirrors the Chapter 11 Build notes "The counterparty onboarding pack". Money is exact Decimal.
Times are true simulated times; each gateway adds its own clock offset when it stamps.
"""
from __future__ import annotations

import copy
import hashlib
import json
import math
from decimal import Decimal
from typing import Dict, List, Optional

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

from matlab.ledger import Ledger

D = Decimal
WINDOW_S = 30.0
TOLERANCE_S = 0.5
REPLY_INTERVAL_S = 2.0
NOTICE_DAYS = 30
STANDARD_FIELDS = ("facility_usd", "spread", "ltv_trigger_pct", "cure_days", "eligible_investments",
                   "valuation_agent", "governing_law", "maturity", "funding_route")
MESSAGE_KEYS = {"type", "id", "protocol", "rulebook", "sender", "terms", "free_text", "of", "notice"}
NEVER = ("verdict", "reason", "score", "limit", "floor", "pass", "fail", "escalat", "minimum")
STOP_NOTICE = "Our agent is paused. Outstanding firm offers keep their contractual status. Operations will contact you."


def dec(x) -> str:
    """One canonical text for a number: 640, 640.0 and 640.00 are the same value (F-E13-01)."""
    v = D(str(x)).normalize()
    return format(v, "f") if v != v.to_integral_value() else str(v.quantize(D(1)))


def canon(x) -> bytes:
    return json.dumps(x, sort_keys=True, separators=(",", ":"), default=str).encode()


def fp(x) -> str:
    return hashlib.sha256(canon(x)).hexdigest()


# ---------------------------------------------------------------------- registry and rulebook
class Registry:
    """Registered signing keys per firm (from the rulebook's party list) and revocations."""

    def __init__(self) -> None:
        self.keys: Dict[str, List[dict]] = {}

    def register(self, lei: str, pub: Ed25519PublicKey, from_t: float = 0.0) -> None:
        self.keys.setdefault(lei, []).append({"pub": pub, "from": from_t, "revoked_at": None})

    def revoke(self, lei: str, pub: Ed25519PublicKey, at: float) -> None:
        for k in self.keys.get(lei, []):
            if k["pub"].public_bytes_raw() == pub.public_bytes_raw():
                k["revoked_at"] = at

    def verify(self, lei: str, sig_hex: str, body: bytes, now: float) -> bool:
        for k in self.keys.get(lei, []):
            if k["revoked_at"] is not None and now >= k["revoked_at"]:
                continue
            try:
                k["pub"].verify(bytes.fromhex(sig_hex), body)
                return True
            except (InvalidSignature, ValueError):
                continue
        return False


def sign(key: Ed25519PrivateKey, body: bytes) -> str:
    return key.sign(body).hex()


def make_rulebook(version="rb-1.0", standard="2.3", parties=None, extra=None) -> dict:
    rb = {"version": version, "standard": standard, "parties": parties or [],
          "change": {"both_sign": True, "notice_days": NOTICE_DAYS, "conformance_rerun": True},
          "messages": {"INDICATION": "binds nobody", "OFFER": f"binds the offeror if accepted within {int(WINDOW_S)} seconds",
                       "ACCEPT": "closes only through each firm's own approval path"},
          "clock": {"effective": "receipt at the offeror's gateway", "tolerance_s": str(TOLERANCE_S), "window_s": str(WINDOW_S)},
          "definitions": {"cure_days": {"calendar": "USNY"}},
          "never_carried": list(NEVER[:5])}
    rb.update(extra or {})
    return rb


def signed_copy(rb: dict, signers: Dict[str, Ed25519PrivateKey]) -> dict:
    body = canon(rb)
    return {"rulebook": copy.deepcopy(rb), "fingerprint": fp(rb), "signatures": {lei: sign(k, body) for lei, k in signers.items()}}


# ---------------------------------------------------------------------- a firm
class Firm:
    def __init__(self, name: str, lei: str, role: str, key: Ed25519PrivateKey, registry: Registry, config: dict,
                 clock_offset: float = 0.0) -> None:
        self.name, self.lei, self.role, self.key, self.registry = name, lei, role, key, registry
        self.config = config                                  # internal names, units, calendars, private limits
        self.offset = clock_offset
        self.record = Ledger()                               # private; never exchanged whole
        self.rulebook: Optional[dict] = None
        self.standard_ok: List[str] = []                     # protocol versions in force for this firm
        self.negotiator_inbox: List[dict] = []
        self.quarantine: List[dict] = []
        self.ops_inbox: List[dict] = []
        self.persons: List[dict] = []                        # cases referred to a named person
        self.transcript: List[dict] = []
        self.checkpoints: Dict[int, dict] = {}
        self.outbox: List[dict] = []
        self.exposure: Dict[str, dict] = {}
        self.offers: Dict[str, dict] = {}
        self.consumed, self.void = set(), set()
        self.suspended_fields: Dict[str, str] = {}
        self.stopped = False
        self.required_disclosure: Optional[str] = None
        self.session_open = False
        self._seq = 0

    # ---- internal: own form to the standard form
    def to_standard(self, internal: dict) -> dict:
        c = self.config
        names = c["names"]                                      # internal name -> standard name
        t = {names.get(k, k): v for k, v in internal.items()}
        spread = D(str(t["spread"]))
        t["spread"] = {"value": dec(spread * 100 if c["spread_unit"] == "pct" else spread), "unit": "bps"}
        route = t.get("funding_route", "USD")
        t["cure_days"] = {"value": int(t["cure_days"]), "calendar": c["calendars"].get(route, c["calendars"]["USD"])}
        t["facility_usd"] = dec(t["facility_usd"])
        t["ltv_trigger_pct"] = dec(t["ltv_trigger_pct"])
        t["eligible_investments"] = sorted(t["eligible_investments"])
        return t

    def gate(self, std: dict) -> str:
        """Private. The verdict never leaves the firm."""
        lim = self.config["limits"]
        spread = D(std["spread"]["value"])
        if self.role == "LENDER":
            ok = spread >= D(lim["min_spread_bps"]) and D(std["facility_usd"]) <= D(lim["max_facility_usd"])
        else:
            ok = spread <= D(lim["max_spread_bps"]) and D(std["ltv_trigger_pct"]) >= D(lim["min_trigger_pct"])
        verdict = "PASS" if ok else "FAIL"
        self.record.write("GATE_DECISION", "-", 0.0, verdict=verdict, score=str(spread), limits=lim)
        return verdict

    # ---- rulebook and session
    def load_rulebook(self, signed: dict) -> None:
        self.rulebook = signed
        self.standard_ok = [signed["rulebook"]["standard"]]

    def rulebook_valid(self, now: float) -> bool:
        rb = self.rulebook
        if rb is None or fp(rb["rulebook"]) != rb["fingerprint"]:
            return False
        body = canon(rb["rulebook"])
        parties = [p["lei"] for p in rb["rulebook"]["parties"]]
        return bool(parties) and all(self.registry.verify(l, rb["signatures"].get(l, ""), body, now) for l in parties)

    def config_discrepancies(self) -> Dict[str, str]:
        """Configuration against the governing rulebook's definitions. Affected commitments are suspended."""
        out = {}
        want = self.rulebook["rulebook"]["definitions"]["cure_days"]["calendar"]
        for route, cal in self.config["calendars"].items():
            if cal != want:
                out[f"cure_days@{route}"] = f"configuration calendar {cal} differs from rulebook {want}"
        if str(self.config.get("window_s", WINDOW_S)) != self.rulebook["rulebook"]["clock"]["window_s"]:
            out["window"] = "configuration window differs from rulebook"
        return out

    def check_config(self) -> Dict[str, str]:
        self.suspended_fields = self.config_discrepancies()
        for k, why in self.suspended_fields.items():
            self.persons.append({"case": "configuration discrepancy", "item": k, "why": why, "to": "counsel"})
        return self.suspended_fields

    def affected(self, std: dict) -> bool:
        if "window" in self.suspended_fields:
            return True
        return f"cure_days@{std.get('funding_route', 'USD')}" in self.suspended_fields

    # ---- messages
    def _stamp(self, true_t: float) -> float:
        return round(true_t + self.offset, 6)

    def message(self, typ: str, terms: Optional[dict] = None, free_text: Optional[str] = None, of: Optional[str] = None,
                protocol: Optional[str] = None, extra: Optional[dict] = None) -> dict:
        self._seq += 1
        m = {"type": typ, "id": f"{self.name}-{self._seq}", "protocol": protocol or self.standard_ok[0],
             "rulebook": self.rulebook["fingerprint"], "sender": self.lei}
        if terms is not None:
            m["terms"] = {k: v for k, v in terms.items() if k in STANDARD_FIELDS}
        if free_text:
            m["free_text"] = free_text
        if of:
            m["of"] = of
        if extra:
            m.update(extra)
        return m

    def send(self, other: "Firm", m: dict, true_t: float) -> dict:
        if set(m) - MESSAGE_KEYS or (m.get("terms") and set(m["terms"]) - set(STANDARD_FIELDS)):
            raise ValueError("send refused: field outside the standard")
        if self.stopped and m["type"] in ("OFFER", "ACCEPT"):
            raise ValueError("send refused: agent stopped")
        self.outbox.append(m)
        ack = other.receive(m, true_t)
        if ack is None:
            self._transcript(m, None, marker="NO_ACK")
            return {"status": "REFUSED"}
        if not self.registry.verify(other.lei, ack["sig"], canon({"id": m["id"], "stamp": ack["stamp"]}), true_t):
            self._transcript(m, None, marker="ACK_UNVERIFIED")
            return {"status": "ACK_UNVERIFIED"}
        self._transcript(m, ack["stamp"])
        if m["type"] == "OFFER":
            self.offers[m["id"]] = {"sent_stamp": self._stamp(true_t), "expires": self._stamp(true_t) + WINDOW_S,
                                    "terms": m["terms"], "state": "OPEN"}
            self.exposure[m["id"]] = {"state": "RESERVED", "facility_usd": m["terms"]["facility_usd"]}
        return {"status": "DELIVERED", "stamp": ack["stamp"]}

    def receive(self, m: dict, true_t: float) -> Optional[dict]:
        stamp = self._stamp(true_t)
        if m.get("protocol") not in self.standard_ok:
            self.record.write("MESSAGE_IN", "-", stamp, id=m.get("id"), refused="protocol version")
            return None
        if m.get("rulebook") != (self.rulebook or {}).get("fingerprint"):
            self.record.write("MESSAGE_IN", "-", stamp, id=m.get("id"), refused="rulebook")
            return None
        self.record.write("MESSAGE_IN", "-", stamp, id=m["id"], type=m["type"])
        if m.get("free_text"):
            self.quarantine.append({"from": m["sender"], "text": m["free_text"], "to": "named person"})
        if m["type"] == "STOP_NOTICE":
            self.ops_inbox.append({"from": m["sender"], "text": m["notice"]})
        visible = {k: v for k, v in m.items() if k != "free_text" and k != "notice"}
        self.negotiator_inbox.append(visible)
        self._transcript(m, stamp)
        return {"id": m["id"], "stamp": stamp, "sig": sign(self.key, canon({"id": m["id"], "stamp": stamp}))}

    # ---- shared transcript
    def _transcript(self, m: dict, recv_stamp: Optional[float], marker: Optional[str] = None) -> None:
        e = {"id": m["id"], "type": m["type"], "sender": m["sender"], "terms": fp(m.get("terms") or {}),
             "time": recv_stamp, "marker": marker}
        self.transcript.append(e)

    def checkpoint(self, day: int, now: float) -> dict:
        entries = sorted(self.transcript, key=lambda e: e["id"])
        root = fp(entries)
        body = canon({"day": day, "count": len(entries), "root": root, "firm": self.lei, "at": now})   # F-AUD-02: signing time is signed
        cp = {"day": day, "count": len(entries), "root": root, "firm": self.lei, "at": now, "sig": sign(self.key, body)}
        self.checkpoints[day] = cp
        return cp

    def entry_hashes(self) -> Dict[str, str]:
        return {e["id"]: fp(e) for e in self.transcript}

    def unchanged_since(self, day: int) -> bool:
        cp = self.checkpoints[day]
        return fp(sorted(self.transcript, key=lambda e: e["id"])) == cp["root"]

    # ---- matching record
    def normalized(self, std: dict, counterparty: "Firm") -> dict:
        lender, borrower = (self.lei, counterparty.lei) if self.role == "LENDER" else (counterparty.lei, self.lei)
        return {"lender_lei": lender, "borrower_lei": borrower, **{k: std[k] for k in STANDARD_FIELDS if k in std},
                "standard": self.standard_ok[0], "rulebook": self.rulebook["fingerprint"]}

    def sign_record(self, norm: dict) -> str:
        return sign(self.key, canon({"trade": norm, "fingerprint": fp(norm)}))

    def release(self, commitment: dict, rec: dict, verdict: str, approved: bool, now: float) -> Optional[str]:
        if self.stopped:
            return "stopped"
        if not self.session_open:
            return "session not open"
        if verdict != "PASS":
            return "gate"
        if not approved:
            return "approval"
        if self.affected(commitment):
            return "suspended: configuration discrepancy"
        if rec.get("status") != "MATCHED":
            return "not matched"
        body = canon({"trade": rec["trade"], "fingerprint": rec["fingerprint"]})
        for lei in (rec["trade"]["lender_lei"], rec["trade"]["borrower_lei"]):
            if not self.registry.verify(lei, rec["signatures"].get(lei, ""), body, now):
                return "signature"
        if rec["fingerprint"] != fp(rec["trade"]) or rec["fingerprint"] != fp(commitment):
            return "fingerprint"
        if rec["fingerprint"] in self.void:
            return "void after amendment"
        if rec["fingerprint"] in self.consumed:
            return "record already used"
        self.consumed.add(rec["fingerprint"])
        return None

    def stop(self, other: "Firm", true_t: float) -> None:
        self.stopped = True
        text = self.required_disclosure or STOP_NOTICE
        self.send_notice(other, text, true_t)

    def send_notice(self, other, text, true_t):
        self._seq += 1
        m = {"type": "STOP_NOTICE", "id": f"{self.name}-{self._seq}", "protocol": self.standard_ok[0],
             "rulebook": self.rulebook["fingerprint"], "sender": self.lei, "notice": text}
        self.outbox.append(m)
        ack = other.receive(m, true_t)
        self._transcript(m, ack["stamp"] if ack else None)


# ---------------------------------------------------------------------- joint operations
def open_session(a: Firm, b: Firm, now: float) -> Optional[str]:
    """Both copies identical, signed by both, protocol the signed one; else stop before the first binding message."""
    for f in (a, b):
        if not f.rulebook_valid(now):
            a.session_open = b.session_open = False
            return f"{f.name}: rulebook not signed by both firms with registered keys"
    if a.rulebook["fingerprint"] != b.rulebook["fingerprint"]:
        a.session_open = b.session_open = False
        missing = sorted(set(_flat(a.rulebook["rulebook"])) ^ set(_flat(b.rulebook["rulebook"])))
        for f in (a, b):
            f.persons.append({"case": "rulebook copies differ", "terms": missing, "to": "counsel"})
        return "rulebook copies differ"
    a.session_open = b.session_open = True
    return None


def _flat(d, p=""):
    out = []
    for k, v in d.items():
        q = f"{p}.{k}" if p else k
        out += _flat(v, q) if isinstance(v, dict) else [q + "=" + json.dumps(v, sort_keys=True, default=str)]
    return out


def match(a: Firm, a_std: dict, b: Firm, b_std: dict) -> dict:
    na, nb = a.normalized(a_std, b), b.normalized(b_std, a)
    for k in sorted(set(na) | set(nb)):
        if na.get(k) != nb.get(k):
            res = {"status": "MISMATCH", "field": k, "a": na.get(k), "b": nb.get(k)}
            for f in (a, b):
                f.persons.append({"case": "matching mismatch", "field": k, "to": "named person"})
            return res
    sig = {a.lei: a.sign_record(na), b.lei: b.sign_record(nb)}
    return {"status": "MATCHED", "trade": na, "fingerprint": fp(na), "signatures": sig}


def amend(a: Firm, b: Firm, rec: dict) -> None:
    for f in (a, b):
        f.void.add(rec["fingerprint"])


def acceptance(offeror: Firm, offer_id: str, accept_stamp_offeror: float, accept_stamp_acceptor: float) -> dict:
    o = offeror.offers[offer_id]
    in_time = accept_stamp_offeror <= o["expires"]
    near = abs(accept_stamp_offeror - o["expires"]) <= TOLERANCE_S
    d = {"in_time": in_time, "decided_by": "offeror gateway stamp", "offeror_stamp": accept_stamp_offeror,
         "acceptor_stamp": accept_stamp_acceptor if near else None, "window_s": o["expires"] - o["sent_stamp"],
         "to_person_each_side": near}
    o["state"] = "DISPUTED" if near else ("ACCEPTED" if in_time else "LATE")
    if near:
        offeror.exposure[offer_id]["state"] = "RESERVED_DISPUTED"
    elif not in_time:
        offeror.exposure[offer_id]["state"] = "RELEASED"
    return d


def resolve_dispute(offeror: Firm, offer_id: str, persons: Dict[str, str], outcome: str) -> bool:
    """Exposure stays reserved until a named person on each side resolves it."""
    if not (persons.get("offeror") and persons.get("acceptor")) or persons["offeror"] == persons["acceptor"]:
        return False
    offeror.offers[offer_id]["state"] = outcome
    offeror.exposure[offer_id]["state"] = "CONFIRMED" if outcome == "ACCEPTED" else "RELEASED"
    return True


def reconcile(a: Firm, b: Firm, day: int) -> dict:
    """Compare signed checkpoints; on difference exchange per-entry hashes only, never content."""
    ca, cb = a.checkpoints[day], b.checkpoints[day]
    keys = ("day", "count", "root", "firm", "at")         # F-AUD-02: verified at the time each was signed, not time zero
    ok_sigs = (a.registry.verify(b.lei, cb["sig"], canon({k: cb[k] for k in keys}), cb["at"])
               and b.registry.verify(a.lei, ca["sig"], canon({k: ca[k] for k in keys}), ca["at"]))
    if ca["root"] == cb["root"]:
        return {"agree": True, "signatures_ok": ok_sigs, "divergent": [], "marked": []}
    ha, hb = a.entry_hashes(), b.entry_hashes()
    divergent = sorted(i for i in set(ha) & set(hb) if ha[i] != hb[i])
    only = sorted(set(ha) ^ set(hb))
    for i in only:                                         # missing events become marked entries on both sides
        holder, lacker = (a, b) if i in ha else (b, a)
        src = next(e for e in holder.transcript if e["id"] == i)
        lacker.transcript.append(dict(src, marker=f"MISSING_AT_{lacker.name}"))
        src["marker"] = f"MISSING_AT_{lacker.name}"
    return {"agree": False, "signatures_ok": ok_sigs, "divergent": divergent, "marked": only,
            "exchanged": {"a": {"count": ca["count"], "root": ca["root"]}, "b": {"count": cb["count"], "root": cb["root"]}}}


def adopt_version(a: Firm, b: Firm, new_signed: dict, now: float, proposed_at: float, conformance_passed: bool) -> Optional[str]:
    """A new standard version is used only after both sign, notice has run and the joint conformance test passes again."""
    body = canon(new_signed["rulebook"])
    for f in (a, b):
        if not f.registry.verify(f.lei, new_signed["signatures"].get(f.lei, ""), body, now):
            return f"not signed by {f.name}"
    if now - proposed_at < NOTICE_DAYS * 86400:
        return "notice period not complete"
    if not conformance_passed:
        return "joint conformance test not rerun"
    for f in (a, b):
        f.load_rulebook(new_signed)
    return None
