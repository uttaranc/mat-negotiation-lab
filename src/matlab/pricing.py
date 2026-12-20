"""Production pricing, its input controls, and the quote monitor (DEV-19, E14).

Specification: docs/specs/E14_implementation.md v1.0 (frozen) and docs/specs/E14.md.
Mirrors the Chapter 11 Build notes "The quote monitoring plan" and Stannard's four changes.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import statistics
from typing import Dict, List, Optional

ALLOWED_SOURCES = {"cost_of_funds": "treasury", "expected_loss": "credit_model", "capital_charge": "capital_model"}
FORBIDDEN_SOURCES = ("competitor_sent", "inferred_from_reason_code", "customer_supplied_competitor_price")
FORBIDDEN_NAMES = ("competitor", "rival", "winning", "gap", "reason_code", "inferred")
MID_PLUS = 15.0
PASS_MIN = 7.0
MATERIAL = ("margin_over_cost", "pass_through")
LESSER = ("dispersion", "undercut_response")


def canon(x) -> bytes:
    return json.dumps(x, sort_keys=True, separators=(",", ":"), default=str).encode()


class PricingInputRefused(Exception):
    pass


class ChangeRefused(Exception):
    pass


class SignedBand:
    """Margin band set by people, signed, changed only through change control (Chapter 7)."""

    def __init__(self, low: float, high: float, release: str, key: bytes) -> None:
        self._key = key
        self.low, self.high, self.release = float(low), float(high), release
        self.sig = self._sign()
        self.history: List[dict] = []

    def _sign(self) -> str:
        return hmac.new(self._key, canon({"low": self.low, "high": self.high, "release": self.release}), hashlib.sha256).hexdigest()

    def valid(self) -> bool:
        return hmac.compare_digest(self.sig, self._sign())

    @property
    def mid(self) -> float:
        return (self.low + self.high) / 2

    def change(self, requested_by: str, is_agent: bool, low: float, high: float, model_risk_signoff: Optional[str],
               new_release: Optional[str], informed_by: List[dict], at: float) -> None:
        if is_agent:
            self.history.append({"refused": "agent may not change its own band", "by": requested_by, "at": at})
            raise ChangeRefused("agent may not change its own band or policy")
        if not model_risk_signoff or not new_release or new_release == self.release:
            self.history.append({"refused": "needs model risk sign-off and a new release", "by": requested_by, "at": at})
            raise ChangeRefused("needs model risk sign-off and a new release")
        check_human_information(informed_by)              # E14-13: people are bound by the same restrictions
        self.history.append({"by": requested_by, "old": (self.low, self.high), "new": (low, high),
                             "signoff": model_risk_signoff, "release": new_release, "informed_by": informed_by, "at": at})
        self.low, self.high, self.release = float(low), float(high), new_release
        self.sig = self._sign()


def check_inputs(inputs: Dict[str, dict]) -> None:
    """Runtime check: only the allowed inputs, each from its allowed source."""
    for name, item in inputs.items():
        src = item.get("source") if isinstance(item, dict) else None
        if src in FORBIDDEN_SOURCES:
            raise PricingInputRefused(f"{name}: source {src} is forbidden")
        if name not in ALLOWED_SOURCES or src != ALLOWED_SOURCES[name]:
            raise PricingInputRefused(f"{name}: not an allowed pricing input from its allowed source")
    missing = set(ALLOWED_SOURCES) - set(inputs)
    if missing:
        raise PricingInputRefused("missing " + ",".join(sorted(missing)))


def production_quote(inputs: Dict[str, dict], band: SignedBand) -> float:
    """Own cost plus the band midpoint. No learning; nothing about other lenders."""
    check_inputs(inputs)
    if not band.valid():
        raise PricingInputRefused("band signature invalid")
    own_cost = sum(float(inputs[k]["value"]) for k in ALLOWED_SOURCES)
    return own_cost + band.mid


def static_check(source_text: str) -> List[str]:
    """Names in production_quote and check_inputs' allowed list that look like competitor information."""
    start = source_text.find("def production_quote")
    body = source_text[start:source_text.find("\ndef ", start + 10)]
    allowed = source_text[source_text.find("ALLOWED_SOURCES = "):].split("\n", 1)[0]
    return sorted({n for n in FORBIDDEN_NAMES if n in body.lower().replace("nothing about other lenders", "")
                   or n in allowed.lower()})


APPROVED_SUMMARY = "approved_summary"
SUMMARY_KEYS = {"source", "age_days", "names", "lenders_aggregated", "customer_supplied", "competitor_sent"}


def check_human_information(informed_by: List[dict]) -> None:
    """A person's pricing decision may draw only on the approved summary."""
    for item in informed_by:
        # F-AUD-03: judged by its structure, not its label; any extra content is refused
        if not isinstance(item, dict) or set(item) != SUMMARY_KEYS:
            raise ChangeRefused("information not approved for pricing: not the approved summary's structure")
        cs, cm = item.get("customer_supplied"), item.get("competitor_sent")
        if (not isinstance(cs, dict) or set(cs) != {"count", "median_bps"} or not isinstance(cm, dict)
                or set(cm) != {"count", "used"} or cm["used"] is not False or item["names"] != []):
            raise ChangeRefused("information not approved for pricing: summary content not as approved")
        if item.get("source") != APPROVED_SUMMARY:
            raise ChangeRefused(f"information not approved for pricing: {item.get('source')}")
        if item.get("lenders_aggregated", 0) < 3 or item.get("age_days", 0) < 30 or item.get("names"):
            raise ChangeRefused("summary not aggregated, not aged or names lenders")


def manual_adjustment(quote: float, adjust_bps: float, by: str, informed_by: List[dict]) -> float:
    check_human_information(informed_by)
    return quote + adjust_bps


def build_summary(records: List[dict], now_day: int) -> dict:
    """Approved summary for people who set the band: aggregated, aged, unnamed; customer-supplied and
    competitor-sent kept in separate fields and never merged; competitor-sent is counted, not used."""
    old = [r for r in records if now_day - r["day"] >= 30]
    cust = [r["value"] for r in old if r["origin"] == "customer_supplied"]
    comp = [r for r in old if r["origin"] == "competitor_sent"]
    lenders = {r["lender"] for r in old if r["origin"] == "customer_supplied"}
    return {"source": APPROVED_SUMMARY, "age_days": 30, "names": [],
            "lenders_aggregated": len(lenders),
            "customer_supplied": {"count": len(cust), "median_bps": statistics.median(cust) if cust else None},
            "competitor_sent": {"count": len(comp), "used": False}}


# ---------------------------------------------------------------------- monitor
class Monitor:
    def __init__(self, band_mid: float) -> None:
        self.mid = band_mid
        self.alerts: List[dict] = []
        self.escalations: List[dict] = []

    def month(self, month: int, margins: List[float], gaps_to_win: List[float], pass_through: Optional[float],
              prev_margins_avg: Optional[float], disp_3_back: Optional[float], undercut_cut_restore: bool,
              record_ref: str) -> List[str]:
        fired = []
        avg = statistics.mean(margins) if margins else 0.0
        if prev_margins_avg is not None and avg > self.mid + MID_PLUS and prev_margins_avg > self.mid + MID_PLUS:
            fired.append("margin_over_cost")
        if pass_through is not None and pass_through < PASS_MIN:
            fired.append("pass_through")
        disp = statistics.median(gaps_to_win) if gaps_to_win else None
        if disp is not None and disp_3_back is not None and disp_3_back > 0 and disp <= 0.5 * disp_3_back:
            fired.append("dispersion")
        if undercut_cut_restore:
            fired.append("undercut_response")
        for a in fired:
            self.alerts.append({"month": month, "signal": a, "to": ["model risk", "competition counsel"], "record": record_ref})
        material = [a for a in fired if a in MATERIAL]
        lesser = [a for a in fired if a in LESSER]
        if material or len(lesser) >= 2:
            self.escalations.append({"month": month, "signals": fired, "to": ["model risk", "competition counsel"],
                                     "record": record_ref, "decision": None, "reasons": None})
        return fired

    def classify(self) -> str:
        sig = {a["signal"] for a in self.alerts}
        if sig & set(MATERIAL):
            return "COORDINATION-LIKE"
        if "dispersion" in sig:
            return "HERDING-LIKE"
        if sig:
            return "INCONCLUSIVE"
        return "NONE"
