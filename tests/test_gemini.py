import asyncio
import json
from functools import partial

import httpx
import pytest

from backend.agent import Agent, GeminiPlanner
from backend.errors import DeskError
from tests.support import SAM


KEY = "gemini-test-secret"
MESSAGE = "Claim the oldest unclaimed case."


def use_transport(monkeypatch, handler):
    client = partial(httpx.AsyncClient, transport=httpx.MockTransport(handler))
    monkeypatch.setattr(httpx, "AsyncClient", client)


def test_gemini_proposes_and_waits_for_confirmation(client, crm, monkeypatch):
    plan = {"action": "claim", "target": "", "oldest_unclaimed": True}
    plan_json = json.dumps(plan)

    def handle(request):
        assert request.method == "POST"
        assert str(request.url) == (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            "gemini-3.1-flash-lite:generateContent"
        )
        assert request.headers["x-goog-api-key"] == KEY
        assert KEY.encode() not in request.content
        body = json.loads(request.content)
        assert body["contents"] == [{"role": "user", "parts": [{"text": MESSAGE}]}]
        assert body["systemInstruction"] and "tools" not in body
        config = body["generationConfig"]
        assert config["responseMimeType"] == "application/json"
        assert set(config["responseJsonSchema"]["required"]) == set(plan)
        return httpx.Response(200, json={"candidates": [{
            "finishReason": "STOP",
            "content": {"parts": [
                {"text": "internal thoughts", "thought": True},
                {"text": plan_json[:12]}, {"text": plan_json[12:]},
            ]},
        }]})

    use_transport(monkeypatch, handle)
    monkeypatch.delenv("AGENT_PROVIDER", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", KEY)
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    client.app.state.agent = Agent()

    blocked = client.post("/api/agent/message", json={"message": KEY}, headers=SAM)
    assert blocked.status_code == 400
    proposal = client.post("/api/agent/message", json={"message": MESSAGE}, headers=SAM)
    assert proposal.status_code == 200
    assert crm.get("/_admin/writes").json()["writes"] == []

    proposal_id = proposal.json()["proposal"]["id"]
    result = client.post("/api/agent/confirm", json={"proposalId": proposal_id}, headers=SAM)
    assert result.status_code == 200
    assert len(crm.get("/_admin/writes").json()["writes"]) == 1


def test_selection_does_not_fall_back_to_openai(monkeypatch):
    monkeypatch.setenv("AGENT_PROVIDER", "gemini")
    monkeypatch.setenv("OPENAI_API_KEY", "unused")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert Agent().model is None


@pytest.mark.parametrize(("status", "body", "hint"), [
    (429, {"error": {"message": KEY}}, "API quota"),
    (403, {"error": {"message": KEY}}, "denied access"),
    (200, {"candidates": []}, "usable assistant response"),
])
def test_gemini_errors_preserve_the_key(monkeypatch, status, body, hint):
    use_transport(monkeypatch, lambda request: httpx.Response(status, json=body))
    with pytest.raises(DeskError) as caught:
        asyncio.run(GeminiPlanner(KEY)(MESSAGE))
    assert caught.value.status == 503
    assert hint in caught.value.body["message"]
    assert KEY not in str(caught.value.body)
