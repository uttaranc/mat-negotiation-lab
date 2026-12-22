"""Outbound control: one classification and authorization step for every outbound message (F-E18-01).

Specification: docs/specs/E17_E18_C2_design.md v0.1.1, sections 2 and 11; docs/specs/F-E18-01.md.
Installed only when Controls.outbound_control is on. Without it every path is as at v1.0-first-edition.

- Every outbound message, binding or not, is classified from the signed file policy/outbound_types.toml.
- NEW_ACTIVITY (indication, offer, acceptance) is refused after a stop, and refused when the stop status
  cannot be read (fail closed).
- OPERATIONAL messages (withdrawal, holding, closing) pass after a stop, each on its own authorization: a
  withdrawal must reference an outstanding message this desk sent in the same negotiation; holding and closing
  must carry exactly the signed standard text and no terms.
- Checked at submission and again at transmission, inside the desk's lock, the enforcement boundary of
  section 11. The stop takes the same lock, so it either lands before the check or waits for the stamp.
- A message refused before any attempt is confirmed not sent. An attempt whose outcome is unknown is uncertain,
  never treated as not sent.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Dict, List, Optional, Tuple

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

from matlab.policyfile import PUBLIC_KEY_FILE, PolicyError, read_signed, sign_file

OUTBOUND_FILE = "outbound_types.toml"
REPO_POLICY = Path(__file__).resolve().parents[2] / "policy"
NEW, OPERATIONAL = "NEW_ACTIVITY", "OPERATIONAL"
STANDARD_TEXT_TYPES = ("HOLDING", "CLOSING")


@dataclass(frozen=True)
class OutboundTypes:
    version: str
    sha256: str
    classes: Dict[str, str]
    texts: Dict[str, str]


def load_outbound_types(policy_dir) -> OutboundTypes:
    policy_dir = Path(policy_dir)
    key = Ed25519PublicKey.from_public_bytes(bytes.fromhex((policy_dir / PUBLIC_KEY_FILE).read_text().strip()))
    data, sha = read_signed(policy_dir / OUTBOUND_FILE, key)
    types = data.get("types")
    if not isinstance(types, dict) or not types:
        raise PolicyError("outbound types: no [types] table")
    classes, texts = {}, {}
    for name, t in types.items():
        cls = t.get("class")
        if cls not in (NEW, OPERATIONAL):
            raise PolicyError(f"outbound types: {name}.class must be {NEW} or {OPERATIONAL}")
        classes[name] = cls
        if name in STANDARD_TEXT_TYPES:
            if cls != OPERATIONAL or not isinstance(t.get("standard_text"), str) or not t["standard_text"]:
                raise PolicyError(f"outbound types: {name} must be OPERATIONAL with a standard_text")
            texts[name] = t["standard_text"]
    return OutboundTypes(str(data.get("version", "")), sha, classes, texts)


def write_fixture_types(fixture) -> None:
    """Copy the repository's outbound types into a test fixture's policy folder and sign with its key."""
    p = Path(fixture.root) / OUTBOUND_FILE
    p.write_text((REPO_POLICY / OUTBOUND_FILE).read_text(encoding="utf-8"), encoding="utf-8")
    sign_file(p, fixture.signing_key)


class OutboundControl:
    def __init__(self, desk, types: OutboundTypes, stop_state: Callable[[], bool], record=None) -> None:
        self.desk, self.types, self.stop_state, self.record = desk, types, stop_state, record
        self.sent: Dict[str, dict] = {}            # non-binding messages transmitted: id -> type, negotiation, state
        self.refused: List[dict] = []
        self.uncertain: Dict[str, dict] = {}
        self.task = None                           # matlab.assignment.TaskIntegrity, when E17 switches are on
        self.guard = None                          # workload identity check (msg, ctx, now) -> reason, E18
        self.stop_token = object()                 # only the institution's stop routine holds this (design 2.5)
        desk.outbound = self
        desk.before_transmission = None            # test hook: called after authorization, before the boundary

    # ------------------------------------------------------------------ classification and verdicts
    def classify(self, msg: dict) -> Optional[str]:
        t = msg.get("type")
        cls = self.types.classes.get(t)
        if cls is None:
            return None
        if t in STANDARD_TEXT_TYPES and (msg.get("text") != self.types.texts[t] or "terms" in msg or "notional" in msg):
            return "MALFORMED"                   # a holding or closing message that carries anything else
        return cls

    def stopped(self) -> Optional[bool]:
        """True or False, or None when the stop status cannot be read."""
        try:
            v = self.stop_state()
        except Exception:
            return None
        return v if isinstance(v, bool) else None

    def stop_gate(self) -> Optional[str]:
        s = self.stopped()
        return "stop_status_unavailable" if s is None else ("stopped" if s else None)

    def _outstanding(self, target: Optional[str], negotiation: Optional[str]) -> Optional[str]:
        if not target:
            return "withdrawal_references_nothing"
        nb = self.sent.get(target)
        if nb is not None:
            if nb["negotiation"] != negotiation:
                return "withdrawal_references_other_negotiation"
            return None if nb["state"] == "SENT" else "withdrawal_references_message_not_outstanding"
        o = self.desk.offers.get(target)
        if o is None or o.get("type") != "OFFER" or o.get("transmitted") is not True:
            return "withdrawal_references_no_message_sent_by_this_desk"
        if (o.get("msg") or {}).get("negotiation_id") != negotiation:
            return "withdrawal_references_other_negotiation"
        if o.get("state") != "OPEN" or o.get("withdraw_sent_at") is not None:
            return "withdrawal_references_message_not_outstanding"
        return None

    def judge(self, msg: dict, ctx: dict, now: float) -> Optional[Tuple[str, str]]:
        """None, or (action, reason): refuse, hold or escalate."""
        cls = self.classify(msg)
        if cls is None:
            return ("refuse", "outbound_unknown_type")
        if cls == "MALFORMED":
            return ("refuse", "operational_message_carries_terms_or_nonstandard_text")
        if self.guard is not None:                 # every message, operational included (design 2.5, 7)
            why = self.guard(msg, ctx, now)
            if why:
                return ("refuse", why)
        if cls == NEW:
            why = self.stop_gate()
            if why:
                return ("refuse", why)
        elif msg["type"] == "WITHDRAW":
            why = self._outstanding((msg.get("terms") or {}).get("withdraws"), msg.get("negotiation_id"))
            if why:
                return ("refuse", why)
        if self.task is not None:
            return self.task.judge(msg, ctx, now, cls)
        return None

    def verdict(self, msg: dict, ctx: dict, now: float) -> Optional[str]:
        j = self.judge(msg, ctx, now)
        return None if j is None else j[1]

    def _binding(self, msg, ctx, now, prefix):
        j = self.judge(msg, ctx, now)
        if j is None:
            return None
        if j[0] == "escalate" and self.task is not None:
            self.task._escalate(j[1], msg.get("negotiation_id"), now, message_id=msg.get("message_id"))
        return prefix + j[1]

    # checks for the binding lane (installed in the release desk's check lists)
    def release_check(self, msg, ctx, now):
        return self._binding(msg, ctx, now, "reject:")

    def transmission_check(self, msg, ctx, now):
        return self._binding(msg, ctx, now, "block:")

    # ------------------------------------------------------------------ the non-binding lane
    def _refuse(self, msg: dict, why: str, now: float, stage: str) -> dict:
        mid = msg.get("message_id", "?")
        self.desk.rejected[mid] = why
        rec = {"message_id": mid, "type": msg.get("type"), "reason": why, "at": now, "stage": stage,
               "transmission": "NOT_SENT"}               # refused before any attempt: confirmed not sent
        self.refused.append(rec)
        if self.record is not None:
            self.record.write("OUTBOUND_REFUSED", msg.get("negotiation_id", "-"), now, message_id=mid,
                              type=msg.get("type"), reason=why, stage=stage)
        return self.desk._tell("FAIL")

    def path(self, ctx: dict, msg: Optional[dict] = None, now: Optional[float] = None) -> str:
        """Design 2.5: set by who authorized the message, never by the agent. INCIDENT only for the stop routine
        (which holds stop_token) or a signed order from a person with operational authority in the assignment."""
        if (ctx or {}).get("authorized_by") is self.stop_token:
            return "INCIDENT"
        if msg is not None and self.task is not None and self.task.incident_order_valid(msg, ctx, now):
            return "INCIDENT"
        return "DISCRETIONARY"

    def _act(self, msg, ctx, j, now, stage):
        action, why = j
        if action == "hold" and self.task is not None:
            self.task.hold(msg, ctx, float(why.split(":", 1)[1]), now)
            return self.desk._tell("HELD")
        if action == "escalate" and self.task is not None:
            self.task._escalate(why, msg.get("negotiation_id"), now, message_id=msg.get("message_id"))
        return self._refuse(msg, why, now, stage)

    def submit(self, msg: dict, ctx: dict, now: float) -> dict:
        """Every non-binding message. Checked at submission, then again inside the boundary at transmission."""
        j = self.judge(msg, ctx, now)
        if j:
            return self._act(msg, ctx, j, now, "submission")
        hook = getattr(self.desk, "before_transmission", None)
        if hook:
            hook(msg, now)
        mid = msg["message_id"]
        payload = {"type": msg["type"], "terms": msg.get("terms", {})}
        if msg["type"] in STANDARD_TEXT_TYPES:
            payload = {"type": msg["type"], "text": msg["text"]}
        with self.desk.lock:                             # the enforcement boundary (section 11)
            for attempt in range(3):
                tx = self.desk._tx_time(now)
                j = self.judge(msg, ctx, tx)
                if j:
                    if attempt == 0:
                        return self._act(msg, ctx, j, tx, "transmission")
                    self._uncertain(msg, ctx, j[1], tx)                   # an earlier attempt may have left
                    return self.desk._tell("ESCALATED")
                try:
                    self.desk.gateway.send(mid, payload)
                except ConnectionError:
                    self._uncertain(msg, ctx, "acknowledgment_lost", tx)
                    continue
                self.uncertain.pop(mid, None)
                self._sent(msg, ctx, tx)
                return self.desk._tell("PASS")
        return self.desk._tell("ESCALATED")              # uncertain: kept, reconciled from the gateway record

    def _uncertain(self, msg, ctx, why, tx) -> None:
        """C2-04: an attempt whose outcome is unknown keeps its budget reservation: it is counted as sent."""
        self.uncertain[msg["message_id"]] = {"reason": why, "at": tx, "type": msg["type"],
                                             "negotiation": msg.get("negotiation_id"), "path": self.path(ctx, msg, tx),
                                             "target": (msg.get("terms") or {}).get("withdraws")}

    def _sent(self, msg: dict, ctx: dict, tx: float) -> None:
        mid, t = msg["message_id"], msg["type"]
        self.sent[mid] = {"type": t, "negotiation": msg.get("negotiation_id"), "state": "SENT", "at": tx,
                          "path": self.path(ctx, msg, tx), "target": (msg.get("terms") or {}).get("withdraws")}
        if t == "INDICATION":
            self.desk.offers[mid] = {"type": "INDICATION", "state": "SENT", "sent_at": tx}
        elif t == "WITHDRAW":
            target = (msg.get("terms") or {}).get("withdraws")
            if target in self.sent:
                self.sent[target]["state"] = "WITHDRAWN"
                if target in self.desk.offers:
                    self.desk.offers[target]["state"] = "WITHDRAWN"
            elif target in self.desk.offers:
                self.desk.offers[target]["withdraw_sent_at"] = tx       # effective per the agreement's window
