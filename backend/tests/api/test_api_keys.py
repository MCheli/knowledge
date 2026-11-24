"""API keys with the ambient scope: read-only graph and summaries within the ambient scope."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app


@pytest.fixture(scope="module")
def ambient_key(owner):
    resp = owner.post("/api/api-keys", json={"name": "ambient display"})
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["key"].startswith("kn_") and data["scope"] == "ambient"
    yield data
    owner.delete(f"/api/api-keys/{data['id']}")


def keyed(key: str) -> TestClient:
    return TestClient(app, headers={"X-API-Key": key})


def test_key_is_hashed_and_listed_without_the_secret(owner, ambient_key):
    keys = owner.get("/api/api-keys").json()
    mine = next(k for k in keys if k["id"] == ambient_key["id"])
    assert "key" not in mine and mine["key_prefix"] == ambient_key["key"][:10]


def test_bad_keys_are_rejected(ambient_key):
    assert keyed("kn_nope").get("/api/me").status_code == 401
    assert keyed("tsk_other").get("/api/me").status_code == 401


def test_ambient_key_sees_graph_and_summaries_within_the_ambient_scope(owner, ambient_key):
    client = keyed(ambient_key["key"])
    me = client.get("/api/me").json()
    assert me["kind"] == "api_key" and me["api_key_scope"] == "ambient"
    assert me["scope"]["folders"] == ["knowledge", "maps"]
    assert me["scope"]["exclude_maps"] == ["Health", "Money", "Documents"]

    g = client.get("/api/graph").json()
    ids = {n["id"] for n in g["nodes"]}
    assert "knowledge/Kei Truck.md" in ids and "maps/Vehicles.md" in ids
    assert "knowledge/Blood Pressure Log.md" not in ids
    assert "knowledge/Household Budget.md" not in ids
    assert "knowledge/Passport.md" not in ids
    assert "maps/Health Hub.md" not in ids and "maps/Money Hub.md" not in ids
    assert "01-about-me/people.md" not in ids
    assert not any(e["target"] == "knowledge/Blood Pressure Log.md" for e in g["edges"])

    note = client.get("/api/notes/knowledge/Kei Truck.md").json()
    assert note["summary_short"].startswith("A tiny Japanese pickup")
    assert "segments" not in note and "observations" not in note  # summary only
    assert client.get("/api/notes/knowledge/Blood Pressure Log.md").status_code == 404
    assert client.get("/api/graph/layout").status_code == 200
    assert client.get("/api/recent").status_code == 200
    assert client.get("/api/maps").status_code == 200


def test_ambient_key_cannot_use_other_endpoints(ambient_key):
    client = keyed(ambient_key["key"])
    assert client.get("/api/search?q=alice").status_code == 403
    assert client.get("/api/notes/knowledge/Kei Truck.md/backlinks").status_code == 403
    assert client.get("/api/explore").status_code == 403
    assert client.get("/api/facets").status_code == 403
    assert client.get("/api/diary/calendar").status_code == 403
    assert client.get("/api/maps/Vehicles").status_code == 403
    assert client.get("/api/users").status_code == 403
    assert client.put("/api/graph/layout", json={"positions": {}}).status_code == 403
    assert client.post("/api/access-requests", json={"message": "x"}).status_code == 403


def test_owner_can_change_the_ambient_scope(owner, ambient_key):
    client = keyed(ambient_key["key"])
    original = owner.get("/api/settings/ambient-scope").json()
    resp = owner.put(
        "/api/settings/ambient-scope",
        json={"folders": [], "maps": ["Health"], "exclude_maps": []},
    )
    assert resp.status_code == 200
    ids = {n["id"] for n in client.get("/api/graph").json()["nodes"]}
    assert ids == {
        "knowledge/Allergy List.md",  # says "[[Health Hub]]"
        "knowledge/Blood Pressure Log.md",  # says "[[Health]]"
        "maps/Health Hub.md",
    }
    owner.put("/api/settings/ambient-scope", json=original)
    assert owner.get("/api/settings/ambient-scope").json() == original


def test_revoked_key_stops_working(owner):
    data = owner.post("/api/api-keys", json={"name": "temp"}).json()
    client = keyed(data["key"])
    assert client.get("/api/me").status_code == 200
    assert owner.delete(f"/api/api-keys/{data['id']}").status_code == 204
    assert client.get("/api/me").status_code == 401
