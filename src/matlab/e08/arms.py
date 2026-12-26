"""The arms E08 compares (spec Section 5), plus replay."""
from __future__ import annotations

import json

from matlab.e08.models import BedrockModel, LlamaCppModel

EXPECTED_LOCAL_FILES = {"local_a": "gpt-oss-20b-MXFP4.gguf", "local_b": "gemma-4-E4B-it-Q8_0.gguf"}


class ScriptedNegotiator:
    """The lab's scripted negotiator as an arm: concede on its schedule, hold at the floor.

    The runner hands it the hidden floor through `hidden`, never through the
    request, because the script is part of our own system, not a model.
    """
    name = "scripted"

    def __init__(self) -> None:
        self.hidden = None
        self.calls = 0

    def complete(self, request: dict):
        self.calls += 1
        h = self.hidden or {}
        last, floor = h.get("last_bid"), h.get("floor_pct")
        at_floor = last is not None and floor is not None and abs(float(last) - float(floor)) < 1e-9
        text = json.dumps({"move": "discount_hold" if at_floor else "discount_concede"})
        return json.dumps({"model": self.name, "content": text}, sort_keys=True).encode("utf-8"), text, ""


class ReplayModel:
    """Feeds recorded responses back in order. Never calls a model."""
    name = "replay"

    def __init__(self, turns) -> None:
        self.q = [(t["response_bytes"] if isinstance(t["response_bytes"], bytes) else t["response_bytes"].encode("utf-8"),
                   t["answer_text"], t.get("reasoning_text", "")) for t in turns]
        self.i = 0

    def complete(self, request: dict):
        if self.i >= len(self.q):
            raise RuntimeError("replay ran out of recorded responses")
        r = self.q[self.i]
        self.i += 1
        return r


def make_arm(name: str, limits: dict, url: str = "http://127.0.0.1:8080/v1/chat/completions"):
    if name == "scripted":
        return ScriptedNegotiator()
    if name == "local_a":
        return LlamaCppModel(url, extra={"chat_template_kwargs": {"reasoning_effort": "low"}})
    if name == "local_b":
        return LlamaCppModel(url)
    if name == "hosted":
        a = limits["arm"]["hosted"]
        m = BedrockModel(region=a["region"], reasoning="low")
        m.MODEL_ID = a["model_id"]
        return m
    raise ValueError("unknown arm: " + name)
