"""A small client for OpenAI-compatible chat-completion endpoints.

No product feature needs a model to work. Every AI feature has a deterministic reference implementation, and the
model-backed one runs only when ``ICP_LLM_BASE_URL`` and ``ICP_LLM_MODEL`` are set. Results from a live model are
reported separately and name the model that produced them. In a firm, the endpoint would be an approved internal
deployment; the platform sends it synthetic data only.
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import httpx


class LLMError(RuntimeError):
    pass


@dataclass(frozen=True)
class LLMConfig:
    base_url: str
    model: str
    api_key: str | None = None
    timeout_s: float = 60.0

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> LLMConfig | None:
        env = os.environ if env is None else env
        base_url, model = env.get("ICP_LLM_BASE_URL", "").strip(), env.get("ICP_LLM_MODEL", "").strip()
        if not base_url or not model:
            return None
        return cls(base_url.rstrip("/"), model, env.get("ICP_LLM_API_KEY") or None)


_FENCE = re.compile(r"```(?:json)?\s*(\{.*\})\s*```", re.DOTALL)


def extract_json(text: str) -> dict[str, Any]:
    """The first JSON object in a reply, with or without a Markdown code fence around it."""
    match = _FENCE.search(text)
    candidate = match.group(1) if match else text[text.find("{") : text.rfind("}") + 1]
    try:
        value = json.loads(candidate)
    except json.JSONDecodeError as exc:
        raise LLMError(f"the model did not return valid JSON: {exc}") from None
    if not isinstance(value, dict):
        raise LLMError("the model returned JSON that is not an object")
    return value


class ChatClient:
    def __init__(self, config: LLMConfig, transport: httpx.BaseTransport | None = None) -> None:
        self.config = config
        headers = {"Authorization": f"Bearer {config.api_key}"} if config.api_key else {}
        self._http = httpx.Client(
            base_url=config.base_url, headers=headers, timeout=config.timeout_s, transport=transport
        )

    @property
    def name(self) -> str:
        return self.config.model

    def complete(self, system: str, user: str, *, max_tokens: int = 800) -> str:
        body = {
            "model": self.config.model,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
            "temperature": 0,
            "max_tokens": max_tokens,
        }
        try:
            response = self._http.post("/chat/completions", json=body)
            response.raise_for_status()
            return str(response.json()["choices"][0]["message"]["content"])
        except (httpx.HTTPError, KeyError, IndexError, TypeError, ValueError) as exc:
            raise LLMError(f"chat completion failed: {exc}") from None

    def complete_json(self, system: str, user: str, *, max_tokens: int = 800) -> dict[str, Any]:
        return extract_json(self.complete(system, user, max_tokens=max_tokens))

    def close(self) -> None:
        self._http.close()
