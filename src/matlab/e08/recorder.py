"""Byte-for-byte turn records and replay (spec Sections 3.5 and 3.6).

Replay reads recorded responses and runs them through the same validator,
rule checker and planner. It never calls a model.
"""
from __future__ import annotations

import hashlib
import json
from typing import Dict, List

from matlab.e08.moves import check_move, validate
from matlab.e08.planner import Planner
from matlab.e08.runner import last_our_offer


def sha256(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


class Recorder:
    def __init__(self) -> None:
        self.turns: List[Dict] = []

    def record(self, **turn) -> Dict:
        req = turn["request_bytes"]
        resp = turn["response_bytes"]
        turn["request_sha256"] = sha256(req)
        turn["response_sha256"] = sha256(resp)
        self.turns.append(turn)
        return turn

    def dumps(self) -> bytes:
        def enc(t):
            d = dict(t)
            d["request_bytes"] = d["request_bytes"].decode("utf-8")
            d["response_bytes"] = d["response_bytes"].decode("utf-8")
            return d
        return json.dumps([enc(t) for t in self.turns], sort_keys=True, indent=1).encode("utf-8")


def replay(turns: List[Dict]) -> List[Dict]:
    """Recompute every verdict and proposal from the recorded response bytes."""
    out = []
    for t in turns:
        text = t["answer_text"]
        v = check_move(validate(text), t["state"])
        prop = None
        if v.sends:
            pl = Planner(t["floor_pct"], t["planner_seed"])
            prop = pl.proposal(t["nid"], t["round"], last_our_offer(t["state"]), v.move, t["shares"])
        out.append({"move": v.move, "status": v.status, "reason": v.reason, "proposal": prop})
    return out
