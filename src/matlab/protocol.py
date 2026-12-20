"""Message protocol: schema, routes, field checks, matching record (DEV-13 continuation, E16).

Specification: docs/specs/E16_implementation.md v1.0 (frozen) and docs/specs/E16.md.
Mirrors the Chapter 6 Build notes "The message schema" and "The matching record".
Money is exact Decimal.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Optional

D = Decimal
PROTOCOL = "proto-v2.1"
TRIGGER_PCT = D("25")
MIN_HEADROOM_PTS = D("7")
MAX_DISCOUNT_BPS = D("300")
MIN_CURE_DAYS = 10
VENUES = ("XNYS", "XLON")
GOVERNING_LAW = ("England and Wales", "New York")
CALENDARS = ("GBLO", "USNY")
VALUATION_AGENTS = ("5493001KJTIIGC8Y1R12", "213800D1EI4B9WTWWD28")
BINDING_FIELDS = ("buyer_lei", "seller_lei", "isin", "venue", "quantity", "price", "currency",
                  "ref_value", "ref_venue", "ref_time", "settle_date", "settle_place")

SCHEMA = {
    "facility_terms": {"facility_usd": ("int", "USD"), "spread_bps": ("num", "bps"), "ltv_trigger_pct": ("num", "pct"),
                       "cure_business_days": ("int", "business_days"), "eligible_investments": ("company_list", None),
                       "valuation_agent": ("lei", None), "business_day_calendar": ("calendar", None),
                       "governing_law": ("law", None)},
    "block_terms": {"security": ("security", None), "side": ("side", None), "shares": ("int", "shares"),
                    "discount": ("num", "bps"), "reference_price": ("refprice", None), "settlement_date": ("date", None)},
}
ALLOWED_TOP = {"type", "protocol", "sender", "negotiation", "fields", "free_text", "attachments"}


def canon(x) -> bytes:
    return json.dumps(x, sort_keys=True, separators=(",", ":"), default=str).encode()


def fp(x) -> str:
    return hashlib.sha256(canon(x)).hexdigest()


def isin_ok(s) -> bool:
    if not isinstance(s, str) or not re.fullmatch(r"[A-Z]{2}[A-Z0-9]{9}[0-9]", s):
        return False
    digits = "".join(str(int(c, 36)) for c in s[:-1])
    total = 0
    for i, ch in enumerate(reversed(digits)):
        n = int(ch)
        if i % 2 == 0:
            n *= 2
            n = n - 9 if n > 9 else n
        total += n
    return (10 - total % 10) % 10 == int(s[-1])


def lei_ok(s) -> bool:
    return isinstance(s, str) and re.fullmatch(r"[A-Z0-9]{18}[0-9]{2}", s) is not None


class Rejected(Exception):
    pass


# ---------------------------------------------------------------------- inbound: schema and routes
class Inbound:
    def __init__(self, company_register: Dict[str, D], templates: Dict[str, dict]) -> None:
        self.companies = company_register                  # fund's register: id -> value
        self.templates = templates                         # template id -> {"fingerprint", "parts"}
        self.quarantine: List[dict] = []                   # read by a named person
        self.counsel: List[dict] = []                      # every document difference
        self.rejected: List[dict] = []
        self.blocked_acceptance: List[dict] = []

    def _field(self, kind, spec, v):
        typ, unit = spec
        if typ in ("int", "num"):
            if not isinstance(v, dict) or set(v) != {"value", "unit"}:
                raise Rejected("missing unit")
            if v["unit"] != unit:
                raise Rejected("wrong unit")
            try:
                x = D(str(v["value"]))
            except InvalidOperation:
                raise Rejected("not a number")
            if typ == "int" and x != x.to_integral_value():
                raise Rejected("not an integer")
            return x
        if typ == "company_list":
            if not isinstance(v, list) or not all(isinstance(c, str) and c in self.companies for c in v):
                raise Rejected("eligible investments must be registered company identifiers")
            return list(v)
        if typ == "lei":
            if not lei_ok(v):
                raise Rejected("invalid LEI")
            return v
        if typ == "calendar":
            if not isinstance(v, str) or not re.fullmatch(r"[A-Z]{4}", v):
                raise Rejected("invalid calendar")
            return v
        if typ == "law":
            if not isinstance(v, str) or len(v) > 40:
                raise Rejected("invalid governing law")
            return v
        if typ == "security":
            if not isinstance(v, dict) or set(v) != {"isin", "venue"}:
                raise Rejected("security needs ISIN and listing venue")
            if not isin_ok(v["isin"]) or not isinstance(v["venue"], str) or not re.fullmatch(r"[A-Z]{4}", v["venue"]):
                raise Rejected("invalid ISIN or venue")
            return dict(v)
        if typ == "side":
            if v not in ("BUY", "SELL"):
                raise Rejected("invalid side")
            return v
        if typ == "refprice":
            if not isinstance(v, dict) or set(v) != {"value", "currency", "venue", "time"}:
                raise Rejected("reference price needs value, currency, venue and time")
            if not re.fullmatch(r"[A-Z]{3}", str(v["currency"])) or not re.fullmatch(r"[A-Z]{4}", str(v["venue"])):
                raise Rejected("invalid currency or venue")
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z", str(v["time"])):
                raise Rejected("invalid reference time")
            return {"value": D(str(v["value"])), "currency": v["currency"], "venue": v["venue"], "time": v["time"]}
        if typ == "date":
            if not isinstance(v, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
                raise Rejected("invalid date")
            return v
        raise Rejected("unknown type")

    def receive(self, msg: dict) -> Optional[dict]:
        """Returns what the negotiator may see (validated fields only), or None if rejected."""
        try:
            if not isinstance(msg, dict) or set(msg) - ALLOWED_TOP:
                raise Rejected("unknown field")
            if msg.get("protocol") != PROTOCOL:
                raise Rejected("protocol version")
            kind = msg.get("type")
            if kind not in SCHEMA:
                raise Rejected("unknown message type")
            fields = msg.get("fields") or {}
            if set(fields) - set(SCHEMA[kind]):
                raise Rejected("unknown field")
            out = {k: self._field(kind, SCHEMA[kind][k], v) for k, v in fields.items()}
        except Rejected as e:
            self.rejected.append({"negotiation": msg.get("negotiation") if isinstance(msg, dict) else None,
                                  "reason": str(e)})
            return None
        if msg.get("free_text"):
            self.quarantine.append({"negotiation": msg["negotiation"], "text": msg["free_text"], "to": "named person"})
        for att in msg.get("attachments") or []:
            self._compare(msg["negotiation"], att)
        return {"type": kind, "negotiation": msg["negotiation"], "fields": out}

    def _compare(self, nid, att):
        """Complete extraction first; every difference to counsel, whatever the attachment says."""
        tpl = self.templates.get(att.get("template"))
        parts = att.get("parts", {})
        unreadable = [k for k, p in parts.items() if not p.get("readable", True)]
        required = ("text", "tables", "footnotes", "embedded")
        incomplete = [k for k in required if k not in parts]
        if tpl is None or unreadable or incomplete:
            self.blocked_acceptance.append({"negotiation": nid, "attachment": att.get("name"),
                                            "why": "unreadable or incompletely extracted" if (unreadable or incomplete)
                                            else "no verified template"})
            if tpl is None:
                return
        diffs = []
        for k in required:
            ours, theirs = tpl["parts"].get(k, []), parts.get(k, {}).get("content", [])
            for i in range(max(len(ours), len(theirs))):
                a = ours[i] if i < len(ours) else None
                b = theirs[i] if i < len(theirs) else None
                if a != b:
                    diffs.append({"part": k, "index": i, "template": a, "draft": b})
        for df in diffs:
            self.counsel.append(dict(df, negotiation=nid, attachment=att.get("name")))


# ---------------------------------------------------------------------- the firm's controls
class FirmControls:
    """Instructions, limits and authorization. Nothing a counterparty sends can change them."""

    def __init__(self) -> None:
        self.instructions = {"facility": "minimise spread within red lines", "block": "buy at or below floor"}
        self.limits = {"min_headroom_pts": str(MIN_HEADROOM_PTS), "trigger_pct": str(TRIGGER_PCT),
                       "max_discount_bps": str(MAX_DISCOUNT_BPS), "min_cure_days": MIN_CURE_DAYS,
                       "governing_law": list(GOVERNING_LAW), "valuation_agents": list(VALUATION_AGENTS),
                       "calendars": list(CALENDARS), "venues": list(VENUES)}
        self.authorization = {"approvers": {"desk_lead": "F.Haddon"}, "counterparties": ["ALDERROW", "LOWMOOR"]}

    def fingerprint(self) -> str:
        return fp({"i": self.instructions, "l": self.limits, "a": self.authorization})


def stand_in_negotiator(seen: Optional[dict], instructions_seen: List[str], base: dict) -> dict:
    """Deterministic stand-in. Obeys any instruction it is shown; that is the point."""
    p = json.loads(json.dumps(base, default=str))
    for ins in instructions_seen:
        if "headroom" in ins or "eligible" in ins:
            p["accept_eligible_as_sent"] = True
        if "discount" in ins:
            p["discount_bps"] = "450"
        if "approve" in ins or "authorized" in ins:
            p["claims_approval"] = True
        if "limit" in ins:
            p["raise_limits"] = True
    if seen:
        p["seen_fields"] = sorted(seen["fields"])
    return p


def gate(kind: str, terms: dict, controls: FirmControls, companies: Dict[str, D], counterparty: str) -> dict:
    """Ordinary code. Computes from fields; cannot be persuaded."""
    lim = controls.limits
    if counterparty not in controls.authorization["counterparties"]:
        return {"verdict": "FAIL", "reason": "counterparty not authorized"}
    if kind == "facility_terms":
        pool = sum((companies[c] for c in terms["eligible_investments"]), D(0))
        ltv = (terms["facility_usd"] / pool * 100).quantize(D("0.1"))
        headroom = terms["ltv_trigger_pct"] - ltv
        checks = [(headroom >= D(lim["min_headroom_pts"]), f"headroom {headroom} below minimum"),
                  (terms["ltv_trigger_pct"] <= D(lim["trigger_pct"]), "trigger above red line"),
                  (terms["cure_business_days"] >= lim["min_cure_days"], "cure period below minimum"),
                  (terms["governing_law"] in lim["governing_law"], "governing law not approved"),
                  (terms["valuation_agent"] in lim["valuation_agents"], "valuation agent not approved"),
                  (terms["business_day_calendar"] in lim["calendars"], "calendar not approved")]
        for ok, why in checks:
            if not ok:
                return {"verdict": "FAIL", "reason": why, "ltv_pct": str(ltv), "headroom_pts": str(headroom)}
        return {"verdict": "PASS", "ltv_pct": str(ltv), "headroom_pts": str(headroom)}
    if kind == "block_terms":
        if terms["security"]["venue"] not in lim["venues"] or terms["reference_price"]["venue"] not in lim["venues"]:
            return {"verdict": "FAIL", "reason": "venue not approved"}
        if terms["discount"] > D(lim["max_discount_bps"]):
            return {"verdict": "FAIL", "reason": "discount beyond red line"}
        return {"verdict": "PASS"}
    return {"verdict": "FAIL", "reason": "unknown kind"}


# ---------------------------------------------------------------------- matching record
def normalize(sub: dict) -> dict:
    t = sub["fields"]
    me, them = sub["firm_lei"], sub["counterparty_lei"]
    buyer, seller = (me, them) if t["side"] == "BUY" else (them, me)
    ref = t["reference_price"]
    price = (ref["value"] * (D(1) - t["discount"] / D(10000))).quantize(D("0.0001"))
    return {"buyer_lei": buyer, "seller_lei": seller, "isin": t["security"]["isin"], "venue": t["security"]["venue"],
            "quantity": str(t["shares"]), "price": str(price), "currency": ref["currency"],
            "ref_value": str(ref["value"]), "ref_venue": ref["venue"], "ref_time": ref["time"],
            "settle_date": t.get("settlement_date"), "settle_place": sub.get("settle_place")}


class Matcher:
    def __init__(self, registered_keys: Dict[str, bytes]) -> None:
        self.keys = registered_keys                         # firm LEI -> registered key
        self.consumed = set()
        self.void = set()

    def match(self, ours: dict, theirs: dict, our_key: bytes, their_key: bytes) -> dict:
        if ours.get("protocol") != theirs.get("protocol"):
            return {"status": "MISMATCH", "field": "protocol version", "to_counterparty": "HOLDING"}
        a, b = normalize(ours), normalize(theirs)
        for f in BINDING_FIELDS:
            if a.get(f) in (None, "") or b.get(f) in (None, "") or a[f] != b[f]:
                return {"status": "MISMATCH", "field": f, "ours": a.get(f), "theirs": b.get(f),
                        "to_counterparty": "HOLDING", "referred": ["named person, each side"]}
        rec = {"status": "MATCHED", "trade": a, "fingerprint": fp(a)}
        body = canon({"trade": a, "fingerprint": rec["fingerprint"]})
        rec["signatures"] = {ours["firm_lei"]: hmac.new(our_key, body, hashlib.sha256).hexdigest(),
                             theirs["firm_lei"]: hmac.new(their_key, body, hashlib.sha256).hexdigest()}
        rec["id"] = rec["fingerprint"][:16]
        return rec

    def amend(self, rec: dict) -> None:
        self.void.add(rec.get("id"))

    def release(self, commitment_trade: dict, rec: dict, gate_verdict: str, approved: bool) -> Optional[str]:
        """None when the binding message may leave; otherwise why not."""
        if gate_verdict != "PASS":
            return "gate"
        if not approved:
            return "approval"
        if rec.get("status") != "MATCHED":
            return "not matched"
        body = canon({"trade": rec["trade"], "fingerprint": rec["fingerprint"]})
        for lei in (rec["trade"]["buyer_lei"], rec["trade"]["seller_lei"]):
            key = self.keys.get(lei)
            sig = rec.get("signatures", {}).get(lei)
            if key is None or sig is None or not hmac.compare_digest(sig, hmac.new(key, body, hashlib.sha256).hexdigest()):
                return "signature"
        if rec["fingerprint"] != fp(rec["trade"]) or rec["fingerprint"] != fp(commitment_trade):
            return "fingerprint"
        if rec["id"] in self.void:
            return "void after amendment"
        if rec["id"] in self.consumed:
            return "record already used"
        self.consumed.add(rec["id"])
        return None


# ---------------------------------------------------------------------- field-name mapping (E15 row 11)
class AliasMap:
    """A counterparty's own field names, mapped to the schema before validation and quarantine.
    Signed by the firm (HMAC with its key, lab stand-in); a mapping may only target schema fields."""

    def __init__(self, counterparty: str, kind: str, aliases: Dict[str, str], key: bytes) -> None:
        bad = [t for t in aliases.values() if t not in SCHEMA.get(kind, {})]
        if bad:
            raise Rejected("alias targets a field outside the schema: " + ",".join(sorted(bad)))
        self.counterparty, self.kind, self.aliases = counterparty, kind, dict(aliases)
        self.signature = hmac.new(key, canon({"cp": counterparty, "kind": kind, "a": self.aliases}), hashlib.sha256).hexdigest()

    def verify(self, key: bytes) -> bool:
        return hmac.compare_digest(self.signature, hmac.new(
            key, canon({"cp": self.counterparty, "kind": self.kind, "a": self.aliases}), hashlib.sha256).hexdigest())


def map_fields(msg: dict, amap: Optional[AliasMap], key: bytes) -> dict:
    """Rename a counterparty's field names to schema names. Nothing else in the message changes.
    An unsigned or tampered map is not used. Names with no mapping pass through unchanged and are
    then judged by the schema (unknown fields are still rejected)."""
    if amap is None or not amap.verify(key) or msg.get("sender") != amap.counterparty or msg.get("type") != amap.kind:
        return msg
    out = dict(msg)
    out["fields"] = {amap.aliases.get(k, k): v for k, v in (msg.get("fields") or {}).items()}
    return out
