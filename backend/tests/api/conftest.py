"""API test fixtures: one app (index built once), fresh cookie jars per role."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app

OWNER = "owner@example.com"
VIEWER = "viewer@example.com"
EDITOR = "editor@example.com"


@pytest.fixture(scope="session")
def server():
    """The running app (lifespan builds the index once for the whole test session)."""
    with TestClient(app) as client:
        yield client


def login(server: TestClient, email: str) -> TestClient:
    client = TestClient(app)  # no lifespan: shares the app, gets its own cookie jar
    resp = client.post("/api/auth/dev-login", json={"email": email})
    assert resp.status_code == 200, resp.text
    return client


@pytest.fixture(scope="session")
def owner(server):
    return login(server, OWNER)


@pytest.fixture
def anon(server):
    return TestClient(app)


@pytest.fixture
def viewer(server, owner):
    """A viewer with no grants yet. Tests add grants through the owner API."""
    client = login(server, VIEWER)
    user = next(u for u in owner.get("/api/users").json() if u["email"] == VIEWER)
    for g in user["grants"]:
        owner.delete(f"/api/users/{user['id']}/grants/{g['id']}")
    client.user_id = user["id"]  # type: ignore[attr-defined]
    return client


def grant(owner: TestClient, user_id: int, kind: str, value: str) -> None:
    resp = owner.post(f"/api/users/{user_id}/grants", json={"kind": kind, "value": value})
    assert resp.status_code == 201, resp.text
