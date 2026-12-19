"""Counterparty and security eligibility store (Chapter 3).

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


@dataclass
class EligibilityRecord:
    lei: str
    parent_lei: str              # budgets are counted at the parent, so affiliates share one
    kyc_aml_cleared: bool
    nda_in_place: bool
    mandate_ok: bool
    credit_line_usd: float


class EligibilityStore:
    def __init__(self) -> None:
        self.records: Dict[str, EligibilityRecord] = {}
        self.restricted_securities: set = set()   # restricted list and MNPI watch list

    def add(self, rec: EligibilityRecord) -> None:
        self.records[rec.lei] = rec

    def check(self, lei: str, security: Optional[str] = None) -> Optional[EligibilityRecord]:
        rec = self.records.get(lei)
        if rec is None or not (rec.kyc_aml_cleared and rec.nda_in_place and rec.mandate_ok):
            return None
        if security is not None and security in self.restricted_securities:
            return None
        return rec
