"""Exercise the planner's HTTP boundary without real credentials or model calls."""

import asyncio
import json
import logging
from functools import partial

import httpx
import pytest

from backend.agent import Agent, OpenAIPlanner
from backend.errors import DeskError

KEY = "test-only-planner-key"
MESSAGE = "What is blocking 00100442?"


def test_openai_remains_available_with_explicit_provider(monkeypatch):
    monkeypatch.setenv("AGENT_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", KEY)
    assert isinstance(Agent().model, OpenAIPlanner)


def call_planner(monkeypatch, handler):
    client = partial(httpx.AsyncClient, transport=httpx.MockTransport(handler))
    monkeypatch.setattr(httpx, "AsyncClient", client)
    monkeypatch.setenv("OPENAI_MODEL", "test-model")
    return asyncio.run(OpenAIPlanner(KEY)(MESSAGE))


def test_structured_request_and_reasoning_before_text(monkeypatch):
    plan = {"action": "blockers", "target": "00100442", "oldest_unclaimed": False}

    def handler(request):
        assert request.method == "POST"
        assert str(request.url) == "https://api.openai.com/v1/responses"
        assert request.headers["Authorization"] == f"Bearer {KEY}"
        body = json.loads(request.content)
        assert body["input"] == MESSAGE and body["model"] == "test-model"
        assert body["instructions"] and body["store"] is False
        assert KEY.encode() not in request.content and not body.get("tools")
        output = body["text"]["format"]
        assert output["type"] == "json_schema" and output["name"] and output["strict"] is True
        schema = output["schema"]
        assert set(schema["required"]) == set(plan) and schema["additionalProperties"] is False
        return httpx.Response(200, json={"output": [
            {"type": "reasoning", "summary": []},
            {"type": "message", "role": "assistant", "content": [
                {"type": "output_text", "text": json.dumps(plan)},
            ]},
        ]})

    assert call_planner(monkeypatch, handler) == plan


@pytest.mark.parametrize(("failure", "status", "provider_code", "hint"), [
    ("http_error", 401, "invalid_api_key", "authenticate"),
    ("http_error", 403, "permission_denied", "permissions"),
    ("http_error", 404, "model_not_found", "configured model"),
    ("http_error", 429, "insufficient_quota", "billing"),
    ("http_error", 429, "rate_limit_exceeded", "limiting requests"),
    ("timeout", None, None, "too long"),
    ("network", None, None, "could not connect"),
    ("refusal", None, None, "usable assistant response"),
])
def test_provider_failures_are_safe_to_return_to_the_browser(
    monkeypatch, caplog, failure, status, provider_code, hint,
):
    caplog.set_level(logging.DEBUG)

    def handler(request):
        if failure == "timeout":
            raise httpx.ReadTimeout(KEY, request=request)
        if failure == "network":
            raise httpx.ConnectError(KEY, request=request)
        if failure == "http_error":
            return httpx.Response(status, json={"error": {"code": provider_code, "message": KEY}})
        refusal = {"type": "refusal", "refusal": KEY}
        return httpx.Response(200, json={"output": [{"type": "message", "content": [refusal]}]})

    with pytest.raises(DeskError) as error:
        call_planner(monkeypatch, handler)
    assert error.value.status == 503
    assert error.value.body["error"] == "agent_unavailable"
    assert hint in error.value.body["message"]
    assert KEY not in str(error.value.body) + str(error.value) + caplog.text
