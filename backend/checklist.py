"""Onboarding rules. All inputs are CRM records or an explicit clock reading."""

import re
from datetime import date, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo


CHICAGO = ZoneInfo("America/Chicago")
_SUBJECTS = {
    "order equipment": "equipment_ordered",
    "order equipment - 3pl": "equipment_ordered",
    "conduct kickoff meeting": "kickoff_held",
    "set up online ordering": "online_ordering",
}
TASK_KEYS = frozenset(_SUBJECTS.values())


def age_days(created_at: str, now: datetime) -> int:
    created = datetime.fromisoformat(created_at).astimezone(CHICAGO).date()
    return max(0, (now.astimezone(CHICAGO).date() - created).days)


def _item(key: str, status: str, message: str, **extra) -> dict:
    return {"key": key, "status": status, "message": message, "completable": False, **extra}


def _account_items(account: dict | None) -> tuple[dict, dict]:
    if account is None:
        return (
            _item("restaurant_linked", "UNKNOWN", "Account could not be loaded"),
            _item("owner_contact", "UNKNOWN", "Account could not be loaded"),
        )

    linked = (
        _item("restaurant_linked", "OK", "Restaurant linked")
        if account["restaurantId"]
        else _item("restaurant_linked", "TODO", "Restaurant not created yet")
    )
    contacts = [c for c in account["contacts"] if c["role"] == "contract"]
    if not contacts:
        contact = _item("owner_contact", "FAIL", "No contract contact on file")
    elif any((c.get("email") or "").strip() for c in contacts):
        contact = _item("owner_contact", "OK", "Contract contact has an email")
    else:
        contact = _item("owner_contact", "WARN", "Contract contact needs an email")
    return linked, contact


def _tax_rate(deal: dict | None, has_deal: bool) -> dict:
    if not has_deal:
        return _item("tax_rate", "TODO", "No deal yet")
    if deal is None:
        return _item("tax_rate", "UNKNOWN", "Deal could not be loaded")

    # Reject scientific notation, separators and other sales notes before parsing.
    raw = deal.get("taxRate")
    number = raw.strip().removesuffix("%").strip() if isinstance(raw, str) else ""
    if re.fullmatch(r"(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)", number):
        rate = Decimal(number)
        if 0 < rate < 1:
            rate *= 100
        if 2 <= rate <= 15:
            return _item("tax_rate", "OK", f"Tax rate {rate.normalize():f}%")
    return _item("tax_rate", "WARN", "Tax rate needs review")


def _latest_tasks(tasks: list[dict]) -> dict[str, dict]:
    latest = {}
    for task in tasks:
        key = _SUBJECTS.get(task["subject"].strip().casefold())
        if not key or task["status"] == "Canceled":
            continue
        # A stable ID tiebreaker matches the CRM's order for simultaneous tasks.
        rank = (datetime.fromisoformat(task["createdAt"]), task["id"])
        if key not in latest or rank > latest[key][0]:
            latest[key] = (rank, task)
    return {key: task for key, (_, task) in latest.items()}


def _task_item(key: str, latest: dict[str, dict] | None, today: date) -> dict:
    if latest is None:
        return _item(key, "UNKNOWN", "Tasks could not be loaded")
    task = latest.get(key)
    if task is None:
        return _item(key, "TODO", "No matching task yet")

    ref = {field: task[field] for field in ("id", "version", "status")}
    if task["status"] == "Completed":
        return _item(key, "OK", "Task completed", task=ref)

    if key == "kickoff_held" and task.get("dueDate"):
        overdue = (today - date.fromisoformat(task["dueDate"])).days
        if overdue > 0:
            unit = "day" if overdue == 1 else "days"
            return _item(
                key, "WARN", f"Kickoff meeting is {overdue} {unit} overdue",
                task=ref, completable=True, overdueDays=overdue,
            )
    return _item(key, "TODO", task["status"], task=ref, completable=True)


def _readiness(items: list[dict]) -> dict:
    statuses = {item["status"] for item in items}
    if statuses & {"TODO", "WARN", "FAIL"}:
        return _item("ready", "TODO", "Resolve the outstanding steps before going live")
    if "UNKNOWN" in statuses:
        return _item("ready", "UNKNOWN", "Reload the missing data to check readiness")
    return _item("ready", "OK", "Ready to go live")


def checklist(
    case: dict,
    account: dict | None,
    deal: dict | None,
    tasks: list[dict] | None,
    now: datetime,
) -> list[dict]:
    """None indicates a failed read, except when the case itself has no deal."""
    today = now.astimezone(CHICAGO).date()
    latest = _latest_tasks(tasks) if tasks is not None else None
    has_deal = case["dealId"] is not None
    claimed = (
        _item("claimed", "OK", "Assigned to an operator")
        if case["owner"]["type"] == "user"
        else _item("claimed", "TODO", "Waiting for an operator to claim this case")
    )

    if has_deal and deal is None:
        ordering = _item("online_ordering", "UNKNOWN", "Deal could not be loaded")
    elif has_deal and any(
        line["product"].startswith("Online Ordering") for line in deal["lineItems"]
    ):
        ordering = _task_item("online_ordering", latest, today)
    else:
        ordering = _item("online_ordering", "N/A", "Online ordering is not included")

    items = [
        claimed,
        *_account_items(account),
        _tax_rate(deal, has_deal),
        _task_item("equipment_ordered", latest, today),
        _task_item("kickoff_held", latest, today),
        ordering,
    ]
    return [*items, _readiness(items)]
