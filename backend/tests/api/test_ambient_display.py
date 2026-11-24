"""The calls the /ambient kiosk page makes, with an ambient key in the X-API-Key header."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.core.headers import ambient_csp, ambient_frame_ancestors
from app.main import app


@pytest.fixture(scope="module")
def ambient_key(owner):
    resp = owner.post("/api/api-keys", json={"name": "ambient kiosk"})
    assert resp.status_code == 201, resp.text
    data = resp.json()
    yield data["key"]
    owner.delete(f"/api/api-keys/{data['id']}")


def keyed(key: str) -> TestClient:
    return TestClient(app, headers={"X-API-Key": key})


def test_ambient_page_calls_are_allowed_for_ambient_keys(ambient_key):
    """Exactly what frontend/src/views/AmbientView.vue requests on load and every 30 minutes."""
    client = keyed(ambient_key)
    assert client.get("/api/me").json()["api_key_scope"] == "ambient"
    graph = client.get("/api/graph", params={"scope": "default", "include_diary": "false"})
    assert graph.status_code == 200
    nodes = graph.json()["nodes"]
    assert nodes and all("summary_short" in n and "degree" in n for n in nodes)
    layout = client.get("/api/graph/layout", params={"scope": "default"})
    assert layout.status_code == 200 and "positions" in layout.json()
    assert client.get("/api/health").status_code == 200  # the reconnect probe needs no auth


def test_ambient_key_never_receives_diary_or_excluded_notes(ambient_key):
    client = keyed(ambient_key)
    g = client.get("/api/graph", params={"scope": "all", "include_diary": "true"}).json()
    ids = {n["id"] for n in g["nodes"]}
    assert not any(i.startswith("03-diary/") for i in ids)
    assert not any(n["type"] == "diary" for n in g["nodes"])
    assert "knowledge/Blood Pressure Log.md" not in ids
    assert "01-about-me/people.md" not in ids


PRIVATE_NOTES = (
    "knowledge/Blood Pressure Log.md",  # categories: [[Health]]      (old name)
    "knowledge/Allergy List.md",  # categories: [[Health Hub]]  (new name)
    "knowledge/Household Budget.md",  # categories: [[Money]]
    "knowledge/Passport.md",  # categories: [[Documents]]
)
PRIVATE_MAPS = ("maps/Health Hub.md", "maps/Money Hub.md", "maps/Documents Hub.md")


def _visible_ids(client: TestClient) -> set[str]:
    ids = set()
    for params in ({}, {"scope": "all", "include_diary": "true"}):
        ids |= {n["id"] for n in client.get("/api/graph", params=params).json()["nodes"]}
    ids |= {n["path"] for n in client.get("/api/recent", params={"limit": 200}).json()["items"]}
    ids |= {m["path"] for m in client.get("/api/maps").json()["maps"]}
    return ids


def test_excluded_maps_stay_excluded_under_old_and_new_names(owner, ambient_key):
    """The maps were renamed to "Health Hub", "Money Hub" and "Documents Hub". Whether the
    ambient scope says "Health" or "Health Hub", and whether a note says "[[Health]]" or
    "[[Health Hub]]", none of those notes ever reaches an ambient key."""
    client = keyed(ambient_key)
    original = owner.get("/api/settings/ambient-scope").json()
    assert original["exclude_maps"] == ["Health", "Money", "Documents"]  # the default, old names
    try:
        for exclude in (
            ["Health", "Money", "Documents"],
            ["Health Hub", "Money Hub", "Documents Hub"],
            ["health", "MONEY HUB", "documents hub"],
        ):
            owner.put(
                "/api/settings/ambient-scope",
                json={"folders": ["knowledge", "maps"], "maps": [], "exclude_maps": exclude},
            )
            assert client.get("/api/me").json()["scope"]["exclude_maps"] == exclude
            ids = _visible_ids(client)
            assert "knowledge/Kei Truck.md" in ids and "maps/Vehicles.md" in ids, exclude
            for path in PRIVATE_NOTES + PRIVATE_MAPS:
                assert path not in ids, (exclude, path)
                assert client.get(f"/api/notes/{path}").status_code == 404, (exclude, path)
            edges = client.get("/api/graph").json()["edges"]
            assert not any(
                e["source"] in PRIVATE_NOTES + PRIVATE_MAPS
                or e["target"] in PRIVATE_NOTES + PRIVATE_MAPS
                for e in edges
            ), exclude
        # Excluding only Health (old name) hides both Health notes and nothing else private.
        owner.put(
            "/api/settings/ambient-scope",
            json={"folders": ["knowledge", "maps"], "maps": [], "exclude_maps": ["Health"]},
        )
        ids = _visible_ids(client)
        assert "knowledge/Blood Pressure Log.md" not in ids
        assert "knowledge/Allergy List.md" not in ids
        assert "maps/Health Hub.md" not in ids
        assert "knowledge/Household Budget.md" in ids and "knowledge/Passport.md" in ids
    finally:
        owner.put("/api/settings/ambient-scope", json=original)
    assert owner.get("/api/settings/ambient-scope").json() == original


def test_ambient_mode_default_comes_from_the_setting(ambient_key, monkeypatch):
    """/api/me carries KNOWLEDGE_AMBIENT_MODE so the page can fly that mode by default."""
    client = keyed(ambient_key)
    monkeypatch.setattr(settings, "AMBIENT_MODE", "")
    assert client.get("/api/me").json()["ambient_mode"] is None
    monkeypatch.setattr(settings, "AMBIENT_MODE", " Hub-Hop ")
    assert client.get("/api/me").json()["ambient_mode"] == "hubhop"
    monkeypatch.setattr(settings, "AMBIENT_MODE", "warp")
    assert client.get("/api/me").json()["ambient_mode"] is None


def test_key_is_only_accepted_in_the_header(ambient_key):
    """The page keeps the key out of the path and query so it never reaches server logs."""
    anon = TestClient(app)
    assert anon.get("/api/graph", params={"api_key": ambient_key}).status_code == 401
    assert anon.get("/api/graph", params={"key": ambient_key}).status_code == 401
    assert anon.get(f"/api/graph/{ambient_key}").status_code in (401, 404)


def test_ambient_page_frame_ancestors_follow_the_setting(server, monkeypatch):
    # Default: nothing may frame any page, /ambient included.
    assert "frame-ancestors 'none'" in server.get("/ambient").headers["Content-Security-Policy"]
    monkeypatch.setattr(settings, "AMBIENT_FRAME_ANCESTORS", "http://127.0.0.1:8765, bogus")
    csp = server.get("/ambient").headers["Content-Security-Policy"]
    assert "frame-ancestors http://127.0.0.1:8765" in csp
    assert "bogus" not in csp
    # Only that page: the rest of the app stays unframeable.
    other = server.get("/api/health").headers["Content-Security-Policy"]
    assert "frame-ancestors 'none'" in other


def test_frame_ancestor_parsing():
    assert ambient_frame_ancestors("") == []
    assert ambient_frame_ancestors(" https://a.example/ ,http://127.0.0.1:8765,x") == [
        "https://a.example",
        "http://127.0.0.1:8765",
    ]
    assert ambient_csp([]).endswith("frame-ancestors 'none'")
    assert ambient_csp(["'self'"]).endswith("frame-ancestors 'self'")
