"""Disclosure history store (Chapter 4, E03).

Split mechanically from institutional_gate/negotiation_gate.py at tag
v0.1-mandate-baseline (DEV-02). Behavior unchanged; parity is tested in
tests/test_parity_baseline_suite.py and tests/test_parity_outputs.py.
"""
from __future__ import annotations

import hashlib
import json
import math
import random
import time
import uuid
from collections import defaultdict, deque
from dataclasses import asdict, dataclass, field
from datetime import date
from enum import Enum
from typing import Deque, Dict, List, Optional, Tuple

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import (
    Ed25519PrivateKey,
    Ed25519PublicKey,
)

from matlab.core import *  # noqa: F401,F403
from matlab.record import *  # noqa: F401,F403
from matlab.policy import *  # noqa: F401,F403
from matlab.eligibility import *  # noqa: F401,F403
from matlab.sim.models import *  # noqa: F401,F403


@dataclass(frozen=True)
class DisclosureEvent:
    kind: str     # first_look_attested | first_look_claimed | shown_to_other_dealer
    source: str   # venue | internal | counterparty
    detail: str = ""


VERIFIED_SOURCES = frozenset({"venue", "internal"})


class HistoryStore:
    """The gate's own record of who has seen each deal."""

    def __init__(self) -> None:
        self.events: Dict[str, List[DisclosureEvent]] = defaultdict(list)

    def record(self, negotiation_id: str, event: DisclosureEvent) -> None:
        self.events[negotiation_id].append(event)

    def verified_sole_first_look(self, negotiation_id: str) -> bool:
        ev = self.events.get(negotiation_id, [])
        # Adverse information counts from ANY source, including the counterparty.
        if any(e.kind == "shown_to_other_dealer" for e in ev):
            return False
        # Favorable information counts only from a verified source.
        return any(e.kind == "first_look_attested" and e.source in VERIFIED_SOURCES for e in ev)
