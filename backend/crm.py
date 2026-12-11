"""Pipeline CRM transport. All requests, including cursor reads, go through _request."""

import logging
from urllib.parse import quote, urlencode
from uuid import uuid4

import httpx

from .errors import DeskError, conflict, unavailable, unconfirmed

log = logging.getLogger("uvicorn.error")


def segment(value: str) -> str:
    if value in ("", ".", ".."):
        raise DeskError(400, "bad_request", "Invalid CRM identifier.")
    return quote(value, safe="")


def required(part: dict) -> dict:
    if part["status"] == 404:
        raise DeskError(404, "not_found", "The requested record could not be found.")
    if part["status"] != 200:
        raise unavailable()
    return part["body"]


class CRM:
    """A request-scoped counter over a shared connection pool."""

    def __init__(self, client: httpx.AsyncClient, limit: int | None = None):
        self.client = client
        self.limit = limit
        self.calls = 0

    async def _request(self, method: str, path: str, **options) -> dict:
        if self.limit is not None and self.calls >= self.limit:
            raise DeskError(503, "agent_limit", "That search was too large. Try a specific case number.")
        self.calls += 1
        try:
            response = await self.client.request(method, path, **options)
            log.info("CRM %s %s status=%d calls=%d", method, path, response.status_code, self.calls)
            if response.status_code == 504 and method == "PATCH":
                raise unconfirmed()
            if response.status_code == 412:
                raise conflict(response.json())
            if response.status_code >= 500 or response.status_code in (401, 403, 429):
                raise unavailable()
            return required({"status": response.status_code, "body": response.json()})
        except (httpx.RequestError, ValueError):
            # A lost response does not tell us whether a write landed.
            raise (unconfirmed() if method == "PATCH" else unavailable()) from None

    async def get(self, path: str, **params) -> dict:
        return await self._request("GET", path, params=params)

    async def batch(self, **paths: str) -> dict[str, dict]:
        parts = [{"id": name, "method": "GET", "path": path} for name, path in paths.items()]
        data = await self._request("POST", "/v1/batch", json={"requests": parts})
        return {part["id"]: part for part in data["responses"]}

    async def patch(self, path: str, version: int, changes: dict) -> dict:
        headers = {"If-Match": str(version), "Idempotency-Key": str(uuid4())}
        return await self._request("PATCH", path, headers=headers, json=changes)

    async def pages(self, path: str, first: dict | None = None, **params) -> list[dict]:
        page = first if first is not None else await self.get(path, **params)
        records = list(page["records"])
        while cursor := page["nextCursor"]:
            page = await self.get(path, cursor=cursor, **params)
            records.extend(page["records"])
        return records

    async def open_cases(self, owner_id: str | None = None) -> list[dict]:
        filters = {"status": "open"}
        if owner_id:
            filters["ownerId"] = owner_id
        return await self.pages("/v1/cases", **filters)

    async def task_counts(self, cases: list[dict]) -> dict[str, int]:
        counts = {}
        for start in range(0, len(cases), 100):
            ids = ",".join(case["id"] for case in cases[start:start + 100])
            data = await self.get("/v1/task-counts", caseIds=ids)
            if data["unknownIds"]:
                raise unavailable()
            counts.update(data["counts"])
        return counts


def users_path(email: str) -> str:
    return "/v1/users?" + urlencode({"email": email})
