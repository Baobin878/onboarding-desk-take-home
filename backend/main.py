"""The public HTTP contract. Start with python -m backend."""

import os
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Annotated, Literal

import httpx
from fastapi import FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StrictInt
from starlette.exceptions import HTTPException

from .activity import Activity
from .agent import Agent
from .crm import CRM
from .errors import DeskError
from .service import Desk

Operator = Annotated[str, Header(alias="X-Operator-Email")]


class Version(BaseModel):
    version: StrictInt


class TaskVersion(Version):
    taskId: str | None = None


class Message(BaseModel):
    message: str = Field(min_length=1, max_length=1000)


class Decision(BaseModel):
    proposalId: str


def create_app() -> FastAPI:
    fixed = os.getenv("APP_NOW")
    clock = datetime.fromisoformat(fixed) if fixed else None
    if clock is not None and clock.tzinfo is None:
        raise ValueError("APP_NOW must include a timezone.")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        async with httpx.AsyncClient(
            base_url=os.environ["CRM_BASE_URL"].rstrip("/"),
            headers={"Authorization": "Bearer " + os.environ["CRM_TOKEN"]},
            timeout=5, trust_env=False,
        ) as client:
            app.state.crm = client
            app.state.agent = Agent()
            app.state.activity = Activity(os.getenv("ACTIVITY_DB", "activity.sqlite3"))
            try:
                yield
            finally:
                app.state.activity.close()

    app = FastAPI(title="Onboarding Desk", lifespan=lifespan)

    def desk(limit: int | None = None) -> Desk:
        now = clock or datetime.now(timezone.utc)
        return Desk(CRM(app.state.crm, limit), app.state.activity, now)

    @app.exception_handler(DeskError)
    async def desk_error(request: Request, exc: DeskError):
        return JSONResponse(exc.body, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def invalid(request: Request, exc: RequestValidationError):
        return JSONResponse({"error": "bad_request", "message": "Check the request fields and try again."}, 400)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException):
        code = "not_found" if exc.status_code == 404 else "bad_request"
        return JSONResponse({"error": code, "message": "Check the request path and method."}, exc.status_code)

    @app.get("/api/health")
    async def health():
        return {"ok": True}

    @app.get("/api/users")
    async def users():
        return {"users": await desk().users()}

    @app.get("/api/cases")
    async def cases(operator: Operator = "", scope: Literal["all", "mine"] = "all"):
        return {"cases": await desk().cases(scope, operator.strip())}

    @app.get("/api/cases/{id}")
    async def detail(id: str):
        return await desk().detail(id)

    @app.post("/api/cases/{id}/claim")
    async def claim(id: str, body: Version, operator: Operator = ""):
        return await desk().write(id, operator.strip(), body.version)

    @app.post("/api/cases/{id}/steps/{key}/complete")
    async def complete(id: str, key: str, body: TaskVersion, operator: Operator = ""):
        return await desk().write(id, operator.strip(), body.version, key, body.taskId)

    @app.get("/api/activity")
    async def activity(caseId: str | None = None, page: int = Query(1, ge=1), size: int = Query(50, ge=1, le=100)):
        return app.state.activity.page(caseId, page, size)

    @app.get("/api/agent/status")
    async def agent_status():
        return {"available": app.state.agent.model is not None}

    @app.post("/api/agent/message")
    async def agent_message(body: Message, operator: Operator = ""):
        return await app.state.agent.message(desk(limit=10), operator.strip(), body.message.strip())

    @app.post("/api/agent/confirm")
    async def confirm(body: Decision, operator: Operator = ""):
        service = desk(limit=10)
        email = operator.strip()
        proposal = app.state.agent.take(body.proposalId, email, service.now)
        await service.write(proposal.case_id, email, proposal.version, proposal.key, proposal.task_id)
        return {"answer": "Case claimed." if proposal.key is None else "Task completed.", "caseId": proposal.case_id}

    @app.post("/api/agent/cancel")
    async def cancel(body: Decision, operator: Operator = ""):
        app.state.agent.take(body.proposalId, operator.strip(), desk().now)
        return {"answer": "Canceled. No changes were made."}

    return app
