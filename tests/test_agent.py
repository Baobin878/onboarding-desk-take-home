"""Exercise the assistant over HTTP with a scripted model and the real mock CRM."""

import pytest

from tests.support import ALEX, SAM


def plan(action, target="", *, oldest=False):
    return {"action": action, "target": target, "oldest_unclaimed": oldest}


def ask(client, message, *replies):
    calls = []

    async def model(message):
        calls.append(message)
        assert len(calls) <= len(replies), "Unexpected extra model call"
        return replies[len(calls) - 1]

    client.app.state.agent.model = model
    response = client.post("/api/agent/message", headers=SAM, json={"message": message})
    return response, calls


def confirm(client, proposal_id, operator=SAM):
    return client.post("/api/agent/confirm", headers=operator, json={"proposalId": proposal_id})


def test_missing_model_disables_only_the_assistant(client):
    assert client.get("/api/agent/status").json()["available"] is False
    response = client.post("/api/agent/message", headers=SAM, json={"message": "Find Cafe 4"})
    assert response.status_code == 503
    assert client.get("/api/cases").is_success


def test_oldest_claim_requires_one_confirmation_from_same_operator(client, crm, cases):
    crm.post("/_admin/stats/reset")
    response, _ = ask(client, "Claim the oldest unclaimed case", plan("claim", oldest=True))
    assert response.status_code == 200, response.text
    assert client.get("/api/agent/status").json()["available"] is True
    assert crm.get("/_admin/stats").json()["total"] <= 10
    proposal_id = response.json()["proposal"]["id"]
    assert confirm(client, "forged-proposal").status_code == 409
    assert confirm(client, proposal_id, ALEX).status_code == 403
    assert crm.get("/_admin/writes").json()["writes"] == []

    assert confirm(client, proposal_id).status_code == 200
    assert confirm(client, proposal_id).status_code == 409
    write, = crm.get("/_admin/writes").json()["writes"]
    assert write["id"] == cases["Cafe 99"]["id"]  # Cafe 100 is older but owned.
    row, = client.get("/api/activity").json()["rows"]
    assert (row["action"], row["operator"], row["result"]) == ("claim", SAM["X-Operator-Email"], "success")


def test_cancel_invalidates_proposal(client, crm):
    response, _ = ask(client, "Claim Cafe 42", plan("claim", "cAFE 42"))
    proposal_id = response.json()["proposal"]["id"]
    canceled = client.post("/api/agent/cancel", headers=SAM, json={"proposalId": proposal_id})
    assert canceled.status_code == 200
    assert confirm(client, proposal_id).status_code == 409
    assert crm.get("/_admin/writes").json()["writes"] == []


@pytest.mark.parametrize("stale", [False, True])
def test_task_confirmation_uses_proposed_version_and_shared_activity(client, crm, cases, stale):
    case = cases["Long history"]
    task = client.get(f"/api/cases/{case['id']}").json()["checklist"][5]["task"]
    crm.post("/_admin/stats/reset")
    msg = "The kickoff is done for Long history"
    response, calls = ask(client, msg, plan("kickoff_held", "Long history"))
    assert calls == [msg]
    assert crm.get("/_admin/stats").json()["total"] <= 10
    assert crm.get("/_admin/writes").json()["writes"] == []
    if stale:
        crm.post("/_admin/touch", json={"kind": "task", "id": task["id"]}).raise_for_status()

    result = confirm(client, response.json()["proposal"]["id"])
    writes = crm.get("/_admin/writes").json()["writes"]
    row, = client.get("/api/activity").json()["rows"]
    assert (row["action"], row["caseId"]) == ("complete:kickoff_held", case["id"])
    if stale:
        assert result.status_code == 409 and result.json()["error"] == "conflict"
        assert row["result"] == "failed" and row["error"] == "conflict"
        assert writes == []
    else:
        assert result.status_code == 200 and row["result"] == "success"
        assert [w["id"] for w in writes] == [task["id"]]


@pytest.mark.parametrize(("message", "reply"), [
    ("Claim Cafe", plan("claim", "Cafe")),
    ("Close case Cafe 10", plan("unsupported")),
    ("What is blocking Long history?", plan("blockers", "long HISTORY")),
])
def test_ambiguous_unsupported_and_read_only_requests_never_propose(client, crm, message, reply):
    response, calls = ask(client, message, reply)
    assert calls == [message]  # The model never receives CRM records.
    assert response.status_code == 200 and response.json()["answer"]
    assert not response.json().get("proposal")
    assert crm.get("/_admin/writes").json()["writes"] == []


def test_model_can_recover_from_invalid_plan(client, cases):
    response, calls = ask(client, "Find Cafe 42", {}, plan("find", "CAFE 42"))
    assert len(calls) == 2
    assert response.status_code == 200
    body = response.json()
    assert body.get("caseId") == cases["Cafe 42"]["id"] or "Cafe 42" in body["answer"]
    assert not body.get("proposal")


@pytest.mark.parametrize("message", [
    "Change the tax rate for Cafe 10", "Find owner@example.test", "Call +1 555 012 3456",
    "Change it to 8.875%", "Look up integration-only-crm-secret", "Find +1 555 0142",
])
def test_pasted_sensitive_values_never_leave_the_server(client, message):
    response, calls = ask(client, message)
    assert calls == []
    assert response.status_code in (200, 400)
    assert not response.json().get("proposal")
    assert message not in response.text


def test_untrusted_model_cannot_confirm_and_retries_are_bounded(client, crm):
    invalid = {"action": "confirm", "confirmed": True, "target": "Cafe 7"}
    response, calls = ask(client, "Claim Cafe 7", invalid, invalid)
    assert len(calls) == 2
    assert not response.json().get("proposal")
    assert crm.get("/_admin/writes").json()["writes"] == []


def test_canceled_task_keeps_original_conflict_metadata(client, crm, cases):
    case = cases["Long history"]
    detail = client.get(f"/api/cases/{case['id']}").json()
    task = detail["checklist"][5]["task"]
    response, _ = ask(client, "Finish kickoff for Long history", plan("kickoff_held", "Long history"))
    touched = crm.post("/_admin/touch", json={
        "kind": "task", "id": task["id"], "set": {"status": "Canceled"},
    }).json()
    failure = confirm(client, response.json()["proposal"]["id"])
    assert failure.status_code == 409
    assert failure.json()["changedAt"] == touched["lastModifiedAt"]
    assert failure.json()["changedBy"] == touched["lastModifiedBy"]["name"]
    assert crm.get("/_admin/writes").json()["writes"] == []
    assert client.get("/api/activity").json()["rows"][0]["error"] == "conflict"
