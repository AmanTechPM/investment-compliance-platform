from __future__ import annotations

import json

import httpx
import pytest

from icp.ai.client import ChatClient, LLMConfig, LLMError, extract_json


def client_replying(content: str | None, status: int = 200) -> ChatClient:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["temperature"] == 0 and body["messages"][0]["role"] == "system"
        assert request.headers["Authorization"] == "Bearer k"
        if content is None:
            return httpx.Response(status, json={"oops": True})
        return httpx.Response(status, json={"choices": [{"message": {"content": content}}]})

    return ChatClient(LLMConfig("https://llm.example/v1", "test-model", "k"), transport=httpx.MockTransport(handler))


def test_config_from_environment() -> None:
    assert LLMConfig.from_env({}) is None
    assert LLMConfig.from_env({"ICP_LLM_BASE_URL": "https://x.example/v1/"}) is None
    config = LLMConfig.from_env({"ICP_LLM_BASE_URL": "https://x.example/v1/", "ICP_LLM_MODEL": "m"})
    assert config == LLMConfig("https://x.example/v1", "m", None)


def test_json_extraction() -> None:
    assert extract_json('```json\n{"rule": null}\n```') == {"rule": None}
    assert extract_json('Here you go: {"a": 1} thanks') == {"a": 1}
    with pytest.raises(LLMError):
        extract_json("no json here")
    with pytest.raises(LLMError):
        extract_json("[1, 2]")


def test_completion_and_errors() -> None:
    ok = client_replying('{"rule": null, "reason": "a duty"}')
    assert ok.name == "test-model"
    assert ok.complete_json("system", "user") == {"rule": None, "reason": "a duty"}
    ok.close()
    with pytest.raises(LLMError):
        client_replying("x", status=500).complete("s", "u")
    with pytest.raises(LLMError):
        client_replying(None).complete("s", "u")
