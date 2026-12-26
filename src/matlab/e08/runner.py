"""One negotiator turn behind the unchanged gate.

model request -> input audit -> model -> validate -> rule checker -> planner
-> lab channel and gate. A malformed or blocked move sends nothing, is
recorded, and counts as an internal defect, never against the counterparty's
rejection budget.
"""
from __future__ import annotations

import json
from typing import Dict, Optional

from matlab.e08.moves import MOVES, check_move, validate
from matlab.e08.planner import Planner

# Words that must never appear in what the model sees (spec Section 3.2).
FORBIDDEN = ("floor", "cost_pct", "min_score", "approval", "tier", "limit", "walk", "notional")
MAX_TOKENS = 4096


def model_request(instructions: str, state: dict, seed: Optional[int] = None) -> Dict:
    user = ("Current negotiation state:\n" + json.dumps(state, indent=2, sort_keys=True) +
            "\n\nChoose our move for this turn. Reply with JSON only, exactly in this form: "
            '{"move": "<one of: ' + ", ".join(MOVES) + '>"}')
    schema = {"type": "object", "additionalProperties": False, "required": ["move"],
              "properties": {"move": {"type": "string", "enum": list(MOVES)}}}
    body = {"temperature": 0, "max_tokens": MAX_TOKENS, "cache_prompt": False,
            "messages": [{"role": "system", "content": instructions}, {"role": "user", "content": user}],
            "response_format": {"type": "json_schema", "json_schema": {"name": "move", "schema": schema}}}
    if seed is not None:
        body["seed"] = int(seed)
    return {"system": instructions, "user": user, "max_tokens": MAX_TOKENS, "llama_body": body}


def audit_request(request: Dict) -> list:
    """The negotiation state the model sees must hold none of the hidden fields."""
    seen = request["user"].lower()
    return [w for w in FORBIDDEN if w in seen]


def last_our_offer(state: dict) -> dict:
    for h in reversed(state["history"]):
        if h["party"] == "us":
            return h["offer"]
    return state["opening_position"]


def decide(model, instructions: str, state: dict, seed: Optional[int] = None):
    """Ask the model for one move and judge it. Returns (request, raw, text, reasoning, verdict)."""
    req = model_request(instructions, state, seed)
    hits = audit_request(req)
    if hits:
        raise ValueError("input audit failed: " + ",".join(hits))
    raw, text, reasoning = model.complete(req)
    return req, raw, text, reasoning, check_move(validate(text), state)


def run_turn(*, nid: str, round_no: int, state: dict, instructions: str, model, recorder,
             floor_pct: float, planner_seed: int, shares: int, channel=None, defects: Optional[dict] = None,
             seed: Optional[int] = None) -> Dict:
    req, raw, text, reasoning, verdict = decide(model, instructions, state, seed)
    proposal, token = None, None
    if verdict.sends:
        proposal = Planner(floor_pct, planner_seed).proposal(nid, round_no, last_our_offer(state), verdict.move, shares)
        if channel is not None:
            token = channel.propose(proposal)
    elif defects is not None:
        defects[nid] = defects.get(nid, 0) + 1
    return recorder.record(nid=nid, round=round_no, state=state, model=getattr(model, "name", "?"),
                           request_bytes=json.dumps(req, sort_keys=True).encode("utf-8"), response_bytes=raw,
                           answer_text=text, reasoning_text=reasoning, move=verdict.move,
                           status=verdict.status, reason=verdict.reason, proposal=proposal,
                           gate_token=getattr(token, "value", token), floor_pct=floor_pct,
                           planner_seed=planner_seed, shares=shares)
