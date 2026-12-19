"""Hash-chained internal audit log (Chapter 8 record, baseline form).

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


class AuditLog:
    """Append-only, hash-chained record. Each entry commits to the previous
    one, so any edit, deletion or reordering breaks verification. Reasons
    for every decision are written here and nowhere else."""

    GENESIS = "0" * 64

    def __init__(self, path: Optional[str] = None) -> None:
        self.entries: List[dict] = []
        self.path = path

    def write(self, event: str, **data) -> dict:
        prev = self.entries[-1]["hash"] if self.entries else self.GENESIS
        body = {"seq": len(self.entries), "event": event, "data": data, "prev": prev}
        entry = dict(body, hash=sha256_hex(canonical(body)))
        self.entries.append(entry)
        if self.path:
            with open(self.path, "a", encoding="utf-8") as fh:
                fh.write(canonical(entry).decode("utf-8") + "\n")
        return entry

    def head(self) -> str:
        return self.entries[-1]["hash"] if self.entries else self.GENESIS

    def verify(self) -> bool:
        prev = self.GENESIS
        for i, e in enumerate(self.entries):
            body = {"seq": e["seq"], "event": e["event"], "data": e["data"], "prev": e["prev"]}
            if e["seq"] != i or e["prev"] != prev or sha256_hex(canonical(body)) != e["hash"]:
                return False
            prev = e["hash"]
        return True
