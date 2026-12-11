"""Business operations shared by the HTTP routes and the assistant."""

from dataclasses import dataclass
from datetime import datetime

from .activity import Activity
from .checklist import TASK_KEYS, age_days, checklist
from .crm import CRM, required, segment, users_path
from .errors import DeskError, conflict, unavailable


def owner_view(owner: dict) -> dict:
    return {"id": owner["id"], "name": owner["name"], "isQueue": owner["type"] == "queue"}


def case_view(case: dict, now: datetime) -> dict:
    return {
        "id": case["id"], "number": case["number"], "restaurantName": case["account"]["name"],
        "status": case["status"], "owner": owner_view(case["owner"]),
        "ageDays": age_days(case["createdAt"], now), "version": case["version"],
    }


def active_operator(users: dict, email: str) -> dict:
    for user in users["records"]:
        if user["active"] and user["email"].casefold() == email.casefold():
            return user
    raise DeskError(403, "unknown_operator", "Select an active operator to continue.")


@dataclass
class Desk:
    crm: CRM
    activity: Activity
    now: datetime

    async def users(self) -> list[dict]:
        data = await self.crm.get("/v1/users")
        return [{key: u[key] for key in ("id", "name", "email")} for u in data["records"] if u["active"]]

    async def operator(self, email: str) -> dict:
        if not email:
            raise DeskError(403, "unknown_operator", "Select an active operator to continue.")
        return active_operator(await self.crm.get("/v1/users", email=email), email)

    async def cases(self, scope: str, email: str, *, with_counts: bool = True) -> list[dict]:
        owner_id = (await self.operator(email))["id"] if scope == "mine" else None
        cases = await self.crm.open_cases(owner_id)
        rows = [case_view(case, self.now) for case in cases]
        if with_counts:
            counts = await self.crm.task_counts(cases)
            for row in rows:
                row["openTaskCount"] = counts[row["id"]]
        return rows  # The CRM returns cases oldest first across all pages.

    async def related(self, case: dict) -> dict:
        paths = {"account": "/v1/accounts/" + segment(case["account"]["id"])}
        if case["dealId"] is not None:
            paths["deal"] = "/v1/deals/" + segment(case["dealId"])
        paths["tasks"] = "/v1/cases/" + segment(case["id"]) + "/tasks"
        # A batch can return 200 even when one or more subrequests failed.
        try:
            parts = await self.crm.batch(**paths)
        except DeskError as exc:
            if exc.body["error"] not in ("crm_unavailable", "not_found"):
                raise
            return dict.fromkeys(paths)
        data = {key: part["body"] if part["status"] == 200 else None for key, part in parts.items()}
        if data["tasks"] is not None:
            try:
                data["tasks"] = await self.crm.pages(paths["tasks"], first=data["tasks"])
            except DeskError as exc:
                if exc.body["error"] not in ("crm_unavailable", "not_found"):
                    raise
                # A later page may contain a newer matching task. Discard partial history.
                data["tasks"] = None
        return data

    async def detail(self, case_id: str) -> dict:
        case = await self.crm.get("/v1/cases/" + segment(case_id))
        data = await self.related(case)
        return {
            **case_view(case, self.now),
            "checklist": checklist(case, data["account"], data.get("deal"), data["tasks"], self.now),
            "unavailable": [name for name, value in data.items() if value is None],
        }

    async def write(self, case_id: str, email: str, version: int,
                    key: str | None = None, task_id: str | None = None) -> dict:
        """Start the audit scope before the first CRM call, even for an outage."""
        before = after = None
        action = "claim" if key is None else f"complete:{key}"
        try:
            if not email:
                raise DeskError(403, "unknown_operator", "Select an active operator to continue.")
            if key is not None and key not in TASK_KEYS:
                raise DeskError(400, "not_completable", "This step cannot be completed manually.")
            path = "/v1/cases/" + segment(case_id)
            parts = await self.crm.batch(operator=users_path(email), case=path)
            user = active_operator(required(parts["operator"]), email)
            case = required(parts["case"])
            if key is None:
                before = {"owner": case["owner"]["name"]}
                result = await self._claim(case, user, version)
                after = {"owner": result["owner"]["name"]}
                return {"case": result}

            data = await self.related(case)
            items = checklist(case, data["account"], data.get("deal"), data["tasks"], self.now)
            item = next(entry for entry in items if entry["key"] == key)
            if item["status"] == "UNKNOWN":
                raise unavailable()
            # A canceled task disappears from the checklist. It still carries
            # the correct editor and timestamp for the operator's stale view.
            if task_id is not None:
                original = next((t for t in data["tasks"] or [] if t["id"] == task_id), None)
                if original and original["version"] != version:
                    before = {"status": original["status"]}
                    raise conflict(original)
            if not item.get("task"):
                raise DeskError(409, "no_task", "There is no matching task for this step.")
            task = next(t for t in data["tasks"] if t["id"] == item["task"]["id"])
            before = {"status": task["status"]}
            if task["version"] != version or (task_id is not None and task["id"] != task_id):
                raise conflict(task)
            if item["completable"]:
                updated = await self.crm.patch("/v1/tasks/" + segment(task["id"]), version, {"status": "Completed"})
                new_items = checklist(case, data["account"], data.get("deal"), [updated], self.now)
                item = next(entry for entry in new_items if entry["key"] == key)
            after = {"status": item["task"]["status"]}
            return {"item": item}
        except DeskError as exc:
            self.activity.record(self.now, email, action, case_id, before, None, exc.body["error"])
            raise
        finally:
            if after is not None:
                self.activity.record(self.now, email, action, case_id, before, after, None)

    async def _claim(self, case: dict, user: dict, version: int) -> dict:
        if case["version"] != version:
            raise conflict(case)
        if case["owner"]["type"] == "queue":
            case = await self.crm.patch("/v1/cases/" + segment(case["id"]), version, {"ownerId": user["id"]})
        elif case["owner"]["id"] != user["id"]:
            raise DeskError(409, "already_claimed", "Another operator owns this case.", owner=owner_view(case["owner"]))
        return {"id": case["id"], "version": case["version"], "owner": owner_view(case["owner"])}
