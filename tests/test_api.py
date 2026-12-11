"""Exercise our public API against the real Node mock, on an isolated port and database."""

import logging
from contextlib import contextmanager
from datetime import datetime

import pytest

from tests.support import ALEX, NOW, SAM, TOKEN


@contextmanager
def budget(crm, maximum):
    crm.post("/_admin/stats/reset").raise_for_status()
    yield
    stats = crm.get("/_admin/stats").json()
    assert stats["total"] <= maximum, stats


def error(response, status, code):
    assert response.status_code == status, response.text
    body = response.json()
    assert body["error"] == code and body["message"]
    return body


def test_health_users_and_case_pages(client, crm):
    with budget(crm, 0):
        assert client.get("/api/health").status_code == 200
    with budget(crm, 1):
        users = client.get("/api/users").json()["users"]
    assert {u["email"] for u in users} == {"sam@example.test", "alex@example.test"}

    with budget(crm, 3 + 2 + 1):  # 3 pages, 2 groups of counts, optional user lookup
        rows = client.get("/api/cases").json()["cases"]
    assert len(rows) == len({r["id"] for r in rows}) == 103
    assert [r["ageDays"] for r in rows] == sorted((r["ageDays"] for r in rows), reverse=True)
    assert rows[0]["restaurantName"] == "Cafe 100"
    assert rows[0]["owner"]["isQueue"] is False
    assert rows[0]["number"].startswith("00")
    assert next(r for r in rows if r["restaurantName"] == "Long history")["openTaskCount"] == 1
    with budget(crm, 3):
        mine = client.get("/api/cases?scope=mine", headers=SAM).json()["cases"]
    assert mine == [rows[0]]


def test_validation_and_operator_permissions(client, cases, crm):
    path = f"/api/cases/{cases['Cafe 1']['id']}/claim"
    for headers in [{}, {"X-Operator-Email": "former@example.test"}, {"X-Operator-Email": "unknown"}]:
        error(client.get("/api/cases?scope=mine", headers=headers), 403, "unknown_operator")
        error(client.post(path, headers=headers, json={"version": 1}), 403, "unknown_operator")
    error(client.post(path, headers=SAM, json={}), 400, "bad_request")
    error(client.get("/api/cases?scope=closed"), 400, "bad_request")
    error(client.get("/api/cases/missing"), 404, "not_found")
    assert crm.get("/_admin/writes").json()["writes"] == []


def test_failed_deal_is_distinct_from_no_deal(client, cases, crm):
    with budget(crm, 2):
        partial = client.get(f"/api/cases/{cases['Failed deal']['id']}").json()
    assert partial["unavailable"] == ["deal"]
    statuses = {item["key"]: item["status"] for item in partial["checklist"]}
    assert statuses["tax_rate"] == statuses["online_ordering"] == "UNKNOWN"
    assert statuses["owner_contact"] == "OK"
    assert statuses["ready"] == "TODO"

    path = f"/api/cases/{cases['Cafe 1']['id']}"
    missing = client.get(path).json()
    assert missing["unavailable"] == []
    assert missing["checklist"][3]["status"] == "TODO"
    assert missing["checklist"][6]["status"] == "N/A"
    for key, status, code in [("ready", 400, "not_completable"), ("kickoff_held", 409, "no_task")]:
        result = client.post(f"{path}/steps/{key}/complete", headers=SAM, json={"version": 1})
        error(result, status, code)


def test_claim_and_repeat_without_overwriting_owner(client, cases, crm):
    case = cases["Cafe 1"]
    path = f"/api/cases/{case['id']}/claim"
    with budget(crm, 3):
        claimed = client.post(path, headers=SAM, json={"version": case["version"]}).json()["case"]
    assert claimed["owner"]["name"] == "Sam Reed"
    assert claimed["owner"]["isQueue"] is False
    assert claimed["version"] == case["version"] + 1
    body = {"version": claimed["version"]}
    assert client.post(path, headers=SAM, json=body).json()["case"] == claimed
    taken = error(client.post(path, headers=ALEX, json=body), 409, "already_claimed")
    assert taken["owner"] == claimed["owner"]
    assert len(crm.get("/_admin/writes").json()["writes"]) == 1


def test_last_page_task_completion_and_privacy(client, cases, crm, caplog):
    caplog.set_level(logging.DEBUG)
    path = f"/api/cases/{cases['Long history']['id']}"
    with budget(crm, 2 + 2):
        detail = client.get(path).json()
    kickoff = detail["checklist"][5]
    assert kickoff["key"] == "kickoff_held" and kickoff["overdueDays"] == 2
    assert kickoff["completable"] is True
    complete = f"{path}/steps/kickoff_held/complete"
    with budget(crm, 3 + 2):
        result = client.post(complete, headers=SAM, json={"version": kickoff["task"]["version"]})
    item = result.json()["item"]
    assert item["status"] == "OK" and not item["completable"]
    assert item["task"]["id"] == kickoff["task"]["id"]
    assert item["task"]["status"] == "Completed"
    assert item["task"]["version"] == kickoff["task"]["version"] + 1
    repeated = client.post(complete, headers=SAM, json={"version": item["task"]["version"]})
    assert repeated.json()["item"] == item
    assert len(crm.get("/_admin/writes").json()["writes"]) == 1
    for secret in [TOKEN, "@restaurants.invalid", "+1 555", "sensitive-tax-text"]:
        assert secret not in caplog.text


@pytest.mark.parametrize("kind", ["case", "task"])
def test_conflict_names_the_editor_and_logs_failure(client, cases, crm, kind):
    case = cases["Long history"]
    path = f"/api/cases/{case['id']}"
    record, action = case, "claim"
    if kind == "task":
        record = client.get(path).json()["checklist"][5]["task"]
        action = "steps/kickoff_held/complete"
    edited = crm.post("/_admin/touch", json={"kind": kind, "id": record["id"]}).json()
    res = client.post(f"{path}/{action}", headers=SAM, json={"version": record["version"]})
    failure = error(res, 409, "conflict")
    assert failure["changedBy"] == edited["lastModifiedBy"]["name"]
    assert failure["changedAt"] == edited["lastModifiedAt"]
    assert crm.get("/_admin/writes").json()["writes"] == []
    row = client.get("/api/activity").json()["rows"][0]
    assert row["error"] == "conflict" and row["result"] == "failed" and row["after"] is None


def test_timeout_is_unconfirmed_even_when_mock_applied_the_write(client, cases, crm):
    path = f"/api/cases/{cases['Timed out']['id']}/steps/equipment_ordered/complete"
    with budget(crm, 3):
        error(client.post(path, headers=SAM, json={"version": 1}), 503, "write_unconfirmed")
    assert len(crm.get("/_admin/writes").json()["writes"]) == 1
    row = client.get("/api/activity").json()["rows"][0]
    assert row["action"] == "complete:equipment_ordered" and row["error"] == "write_unconfirmed"
    assert row["after"] is None


def test_outage_logs_even_before_patch_and_activity_stays_available(client, cases, crm):
    first, second = cases["Cafe 1"], cases["Cafe 2"]
    assert client.post(f"/api/cases/{first['id']}/claim", headers=SAM, json={"version": 1}).is_success
    crm.post("/_admin/mode", json={"down": True}).raise_for_status()
    path = f"/api/cases/{second['id']}"
    error(client.get(path), 503, "crm_unavailable")
    for action in ["claim", "steps/kickoff_held/complete"]:
        error(client.post(f"{path}/{action}", headers=SAM, json={"version": 1}), 503, "crm_unavailable")
    with budget(crm, 0):
        assert client.get("/api/health").status_code == 200
        latest = client.get("/api/activity?size=1").json()
        previous = client.get("/api/activity?page=2&size=1").json()
        success = client.get("/api/activity", params={"caseId": first["id"]}).json()
    assert latest["total"] == previous["total"] == 3
    assert len(latest["rows"]) == 1
    assert latest["rows"][0]["action"] == "complete:kickoff_held"
    assert previous["rows"][0]["action"] == "claim"
    for row in (latest["rows"][0], previous["rows"][0]):
        assert row["caseId"] == second["id"] and row["operator"] == SAM["X-Operator-Email"]
        assert row["error"] == "crm_unavailable" and row["result"] == "failed"
        assert datetime.fromisoformat(row["at"]) == datetime.fromisoformat(NOW)
    assert success["total"] == 1
    row = success["rows"][0]
    assert row["result"] == "success" and row["before"] and row["after"] != row["before"]
