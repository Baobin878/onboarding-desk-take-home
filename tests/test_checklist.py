from datetime import datetime

import pytest

from backend.checklist import age_days, checklist


# 9 pm on November 9 in Chicago.
NOW = datetime.fromisoformat("2026-11-10T03:00:00Z")


def task(subject, status="Completed", day=1, due=None):
    return {
        "id": f"{subject}-{day}",
        "version": 4,
        "subject": subject,
        "status": status,
        "createdAt": f"2026-11-{day:02}T12:00:00Z",
        "dueDate": due,
    }


@pytest.fixture
def records():
    return {
        "case": {"owner": {"type": "user"}, "dealId": "deal-1"},
        "account": {
            "restaurantId": "123",
            "contacts": [{"role": "contract", "email": "person@example.com"}],
        },
        "deal": {"taxRate": "10.25%", "lineItems": [{"product": "POS"}]},
        "tasks": [task("Order Equipment"), task("Conduct Kickoff Meeting")],
        "now": NOW,
    }


def steps(records):
    return {item["key"]: item for item in checklist(**records)}


def test_complete_case_has_eight_ordered_steps(records):
    items = checklist(**records)
    assert [item["key"] for item in items] == [
        "claimed", "restaurant_linked", "owner_contact", "tax_rate",
        "equipment_ordered", "kickoff_held", "online_ordering", "ready",
    ]
    assert [item["status"] for item in items] == ["OK"] * 6 + ["N/A", "OK"]
    assert all(item["message"] and not item["completable"] for item in items)
    assert "person@example.com" not in str(items)


def test_queue_and_new_restaurant_are_work_in_progress(records):
    records["case"]["owner"]["type"] = "queue"
    records["account"]["restaurantId"] = None
    items = steps(records)
    assert items["claimed"]["status"] == items["restaurant_linked"]["status"] == "TODO"
    assert items["restaurant_linked"]["message"] == "Restaurant not created yet"
    assert items["ready"]["status"] == "TODO"


@pytest.mark.parametrize(("emails", "expected"), [
    ([], "FAIL"), ([None, " "], "WARN"), ([None, "a@example.com"], "OK"),
])
def test_only_contract_contacts_count(records, emails, expected):
    records["account"]["contacts"] = [
        {"role": "other", "email": "other@example.com"},
        *({"role": "contract", "email": value} for value in emails),
    ]
    items = steps(records)
    assert items["owner_contact"]["status"] == expected
    assert items["ready"]["status"] == ("OK" if expected == "OK" else "TODO")


@pytest.mark.parametrize(("raw", "percent"), [
    ("0.08875", "8.875%"), (" 10.250% ", "10.25%"), ("  2 ", "2%"), ("15", "15%"),
    ("0.02", "2%"), ("0.15", "15%"), ("0.1", "10%"),
])
def test_tax_accepts_fractions_and_inclusive_limits(records, raw, percent):
    records["deal"]["taxRate"] = raw
    item = steps(records)["tax_rate"]
    assert item["status"] == "OK"
    assert percent in item["message"]


@pytest.mark.parametrize("raw", [
    "0", "1", "1.0825", "15.01%", "0.0199", "0.151", "-9", "TBD", "8%%", "", None,
    "Infinity", "NaN", "1e1", "8_0", "8.5 see notes",
])
def test_bad_tax_is_a_warning_without_echoing_sales_text(records, raw):
    records["deal"]["taxRate"] = raw
    item = steps(records)["tax_rate"]
    assert item["status"] == "WARN"
    assert item["message"] == "Tax rate needs review"


def test_no_deal_and_unreadable_deal_have_different_outcomes(records):
    records["deal"] = None
    items = steps(records)
    assert items["tax_rate"]["status"] == items["online_ordering"]["status"] == "UNKNOWN"
    assert items["ready"]["status"] == "UNKNOWN"
    records["case"]["dealId"] = None
    items = steps(records)
    assert items["tax_rate"]["status"] == "TODO"
    assert items["online_ordering"]["status"] == "N/A"
    assert items["ready"]["status"] == "TODO"


def test_source_failures_affect_only_dependent_steps_and_blockers_win(records):
    records["account"] = None
    records["tasks"] = None
    items = steps(records)
    assert [item["status"] for item in items.values()] == [
        "OK", "UNKNOWN", "UNKNOWN", "OK", "UNKNOWN", "UNKNOWN", "N/A", "UNKNOWN",
    ]
    records["deal"]["taxRate"] = "TBD"
    assert steps(records)["ready"]["status"] == "TODO"


def test_latest_non_canceled_equipment_task_across_both_subjects(records):
    records["tasks"] = [
        task("Order Equipment", "Canceled", 9),
        task("  ORDER Equipment - 3pl  ", "In Progress", 7),
        task("Order Equipment", "Completed", 4),
        task("Order Equipment for another case", "Completed", 8),
    ]
    item = steps(records)["equipment_ordered"]
    assert item["status"] == "TODO" and item["completable"]
    assert item["task"] == {
        "id": records["tasks"][1]["id"], "version": 4, "status": "In Progress",
    }
    assert steps(records)["kickoff_held"]["status"] == "TODO"
    assert not steps(records)["kickoff_held"]["completable"]


@pytest.mark.parametrize(("due", "overdue"), [
    ("2026-11-06", 3), ("2026-11-09", 0), ("2026-11-10", 0), (None, 0),
])
def test_kickoff_uses_chicago_calendar_days(records, due, overdue):
    records["tasks"].append(task("Conduct Kickoff Meeting", "Not Started", 8, due))
    item = steps(records)["kickoff_held"]
    assert item["completable"]
    assert item["status"] == ("WARN" if overdue else "TODO")
    assert item.get("overdueDays", 0) == overdue
    assert ("overdueDays" in item) == bool(overdue)


def test_completed_kickoff_is_never_overdue(records):
    records["tasks"].append(task("Conduct Kickoff Meeting", "Completed", 3, "2026-11-01"))
    item = steps(records)["kickoff_held"]
    assert item["status"] == "OK" and not item["completable"]
    assert item["task"]["status"] == "Completed"
    assert "overdueDays" not in item


def test_online_ordering_follows_the_deal_even_when_a_task_exists(records):
    records["tasks"].append(task("Set Up Online Ordering", "In Progress"))
    item = steps(records)["online_ordering"]
    assert item["status"] == "N/A" and not item["completable"]
    records["deal"]["lineItems"].append({"product": "Online Ordering Annually"})
    item = steps(records)["online_ordering"]
    assert item["status"] == "TODO" and item["completable"]
    records["tasks"][-1]["status"] = "Completed"
    assert steps(records)["ready"]["status"] == "OK"
    records["tasks"] = None
    assert steps(records)["online_ordering"]["status"] == "UNKNOWN"


def test_age_counts_local_midnights_including_daylight_saving_changes():
    assert age_days("2026-11-09T23:00:00Z", NOW) == 0
    assert age_days("2026-11-09T05:59:59Z", NOW) == 1
    # The spring transition makes this a 23-hour calendar day.
    assert age_days("2026-03-08T06:00:00Z", datetime.fromisoformat("2026-03-09T05:00:00Z")) == 1
