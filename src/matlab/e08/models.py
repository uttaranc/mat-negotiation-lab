"""Model adapters.

StandInModel returns canned answers and is the only model used by the
default test run. LlamaCppModel and BedrockModel make live calls and are
never used by default tests (spec ground rule 4).
"""
from __future__ import annotations

import json
import subprocess
import urllib.request
from typing import Callable, Optional, Tuple


class StandInModel:
    """Returns a fixed answer, or one chosen by a function of the request."""
    name = "stand-in"

    def __init__(self, answer: str = '{"move": "discount_hold"}',
                 chooser: Optional[Callable[[dict], str]] = None) -> None:
        self.answer, self.chooser = answer, chooser
        self.calls = 0

    def complete(self, request: dict) -> Tuple[bytes, str, str]:
        self.calls += 1
        text = self.chooser(request) if self.chooser else self.answer
        resp = {"model": self.name, "content": text, "reasoning": "", "stop": "end_turn"}
        return json.dumps(resp, sort_keys=True).encode("utf-8"), text, ""


class LlamaCppModel:
    """Local llama.cpp server on 127.0.0.1 only. Live; not used by default tests."""

    def __init__(self, url: str = "http://127.0.0.1:8080/v1/chat/completions",
                 extra: Optional[dict] = None, timeout: float = 900) -> None:
        if not url.startswith("http://127.0.0.1"):
            raise ValueError("local arm must use 127.0.0.1 only")
        self.url, self.extra, self.timeout = url, extra or {}, timeout
        self.name = "llama.cpp"

    def complete(self, request: dict) -> Tuple[bytes, str, str]:
        body = {**request["llama_body"], **self.extra}
        r = urllib.request.Request(self.url, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        raw = urllib.request.urlopen(r, timeout=self.timeout).read()
        m = json.loads(raw)["choices"][0]["message"]
        return raw, m.get("content") or "", m.get("reasoning_content") or ""


class BedrockModel:
    """Amazon Bedrock Converse through the AWS CLI, profile e08. Live; not used by default tests."""
    MODEL_ID = "openai.gpt-oss-120b-1:0"

    def __init__(self, profile: str = "e08", region: str = "us-east-1", reasoning: str = "low") -> None:
        self.profile, self.region, self.reasoning = profile, region, reasoning
        self.name = "bedrock:" + self.MODEL_ID

    def complete(self, request: dict) -> Tuple[bytes, str, str]:
        cmd = ["aws", "bedrock-runtime", "converse", "--model-id", self.MODEL_ID,
               "--profile", self.profile, "--region", self.region,
               "--system", json.dumps([{"text": request["system"]}]),
               "--messages", json.dumps([{"role": "user", "content": [{"text": request["user"]}]}]),
               "--inference-config", json.dumps({"maxTokens": request["max_tokens"], "temperature": 0}),
               "--additional-model-request-fields", json.dumps({"reasoning_effort": self.reasoning})]
        p = subprocess.run(cmd, capture_output=True, text=True)
        if p.returncode != 0:
            raise RuntimeError(p.stderr.strip()[:500])
        raw = p.stdout.encode("utf-8")
        blocks = json.loads(raw)["output"]["message"]["content"]
        text = "".join(b.get("text", "") for b in blocks)
        reason = "".join(b.get("reasoningContent", {}).get("reasoningText", {}).get("text", "") for b in blocks)
        return raw, text, reason
