"""Failure windows the Node mock cannot deterministically schedule."""

import asyncio
import logging
from contextlib import closing
from datetime import datetime

import httpx
import pytest

from backend.activity import Activity
from backend.crm import CRM
from backend.errors import DeskError
from backend.service import Desk

NOW = "2026-11-10T03:00:00Z"
OPERATOR = {"id": "u", "name": "Sam", "active": True, "email": "sam@example.test"}
CASE = {
    "id": "c", "number": "003", "createdAt": NOW, "status": "New", "version": 3,
    "account": {"id": "a", "name": "Cafe"}, "dealId": None,
    "owner": {"id": "q", "type": "queue", "name": "Queue"},
}


@pytest.fixture
def activity():
    with closing(Activity(":memory:")) as log:
        yield log


async def run(handler, activity, operation, limit=None):
    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(base_url="https://crm.test", transport=transport) as client:
        desk = Desk(CRM(client, limit), activity, datetime.fromisoformat(NOW))
        return await operation(desk)


def batch(**parts):
    return httpx.Response(200, json={"responses": [
        {"id": key, "status": 200, "body": data} for key, data in parts.items()
    ]})


@pytest.mark.parametrize("status,code", [(409, "conflict"), (503, "write_unconfirmed")])
def test_failure_after_matching_preflight_is_audited_once(activity, caplog, status, code):
    caplog.set_level(logging.DEBUG)
    secret = "private-contact@example.test"
    methods = []

    def handler(request):
        methods.append(request.method)
        if request.method == "POST":
            return batch(case=CASE, operator={"records": [OPERATOR]})
        assert request.headers["If-Match"] == "3"
        if status == 503:
            raise httpx.ReadTimeout(secret, request=request)
        return httpx.Response(412, json={
            "message": secret, "lastModifiedBy": {"name": "Jo"}, "lastModifiedAt": NOW,
        })

    with pytest.raises(DeskError) as failure:
        asyncio.run(run(handler, activity, lambda desk: desk.write("c", OPERATOR["email"], 3)))
    assert methods == ["POST", "PATCH"]
    body = failure.value.body
    assert failure.value.status == status and body["error"] == code
    if status == 409:
        assert (body["changedBy"], body["changedAt"]) == ("Jo", NOW)
    row, = activity.page(None, 1, 10)["rows"]
    assert row["before"] == {"owner": "Queue"} and row["after"] is None
    assert row["result"] == "failed" and row["error"] == code
    assert secret not in str(body) + str(row) + caplog.text


@pytest.mark.parametrize("status", [503, 404])
def test_lost_task_page_discards_earlier_match(activity, status):
    def handler(request):
        if request.url.path == "/v1/cases/c":
            return httpx.Response(200, json=CASE)
        if request.url.path == "/v1/batch":
            old = {"id": "t", "version": 1, "subject": "Order Equipment",
                   "createdAt": NOW, "status": "Completed"}
            return batch(account={"restaurantId": "r", "contacts": []},
                         tasks={"records": [old], "nextCursor": "page2"})
        assert request.url.params["cursor"] == "page2"
        return httpx.Response(status, json={"error": "page_unavailable"})

    detail = asyncio.run(run(handler, activity, lambda desk: desk.detail("c")))
    assert detail["unavailable"] == ["tasks"]
    items = {item["key"]: item for item in detail["checklist"]}
    assert items["equipment_ordered"]["status"] == "UNKNOWN"
    assert not items["equipment_ordered"].get("task")
    assert items["restaurant_linked"]["status"] == "OK"


def test_budget_stops_cursor_loop_before_eleventh_network_send(activity):
    requests = []

    def handler(request):
        requests.append(request)
        assert len(requests) <= 10
        return httpx.Response(200, json={"records": [], "nextCursor": str(len(requests))})

    with pytest.raises(DeskError) as failure:
        asyncio.run(run(handler, activity, lambda desk: desk.cases("all", ""), limit=10))
    assert failure.value.body["error"] == "agent_limit"
    assert len(requests) == 10
