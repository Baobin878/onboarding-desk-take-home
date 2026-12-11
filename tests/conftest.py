import subprocess
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from backend.main import create_app
from tests.support import NOW, TOKEN

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def crm():
    args = [
        "node", "mock-crm/server.mjs", "--host", "127.0.0.1", "--port", "0",
        "--latency", "0", "--now", NOW, "--token", TOKEN,
        "--fixtures", "tests/large_fixture.mjs",
    ]
    with subprocess.Popen(args, cwd=ROOT, stdout=subprocess.PIPE, text=True) as proc:
        try:
            line = proc.stdout.readline().strip()
            assert line.startswith("Mock CRM listening on "), line
            with httpx.Client(base_url=line.split()[-1], trust_env=False) as admin:
                yield admin
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


@pytest.fixture
def client(crm, monkeypatch, tmp_path):
    crm.post("/_admin/reset").raise_for_status()
    monkeypatch.setenv("CRM_BASE_URL", str(crm.base_url).rstrip("/"))
    monkeypatch.setenv("CRM_TOKEN", TOKEN)
    monkeypatch.delenv("AGENT_PROVIDER", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("APP_NOW", NOW)
    monkeypatch.setenv("ACTIVITY_DB", str(tmp_path / "activity.db"))
    with TestClient(create_app()) as app:
        yield app


@pytest.fixture
def cases(client):
    return {c["restaurantName"]: c for c in client.get("/api/cases").json()["cases"]}
