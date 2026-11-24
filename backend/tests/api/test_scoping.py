"""Viewers are default-deny and see only granted maps/folders, in every endpoint."""

from __future__ import annotations

from tests.api.conftest import grant

ALICE = "knowledge/Alice Example.md"
TRUCK = "knowledge/Kei Truck.md"
HATCH = "knowledge/Old Hatchback.md"


def test_viewer_without_grants_sees_nothing(viewer):
    assert viewer.get("/api/me").json()["scope"] == {
        "all": False,
        "folders": [],
        "maps": [],
        "exclude_maps": [],
    }
    assert viewer.get(f"/api/notes/{ALICE}").status_code == 404
    assert viewer.get("/api/search?q=alice").json()["results"] == []
    assert viewer.get("/api/graph").json()["nodes"] == []
    assert viewer.get("/api/maps").json()["maps"] == []
    assert viewer.get("/api/recent").json()["items"] == []
    assert viewer.get("/api/explore").json()["total"] == 0
    assert viewer.get("/api/diary/calendar").json() == {"year": None, "years": [], "days": []}
    f = viewer.get("/api/facets").json()
    assert all(v == [] for v in f.values())


def test_map_grant_scopes_every_endpoint(owner, viewer):
    grant(owner, viewer.user_id, "map", "Vehicles")
    assert viewer.get("/api/me").json()["scope"]["maps"] == ["Vehicles"]

    # notes
    assert viewer.get(f"/api/notes/{TRUCK}").status_code == 200
    assert viewer.get(f"/api/notes/{HATCH}").status_code == 200
    assert viewer.get(f"/api/notes/{ALICE}").status_code == 404
    assert viewer.get("/api/notes/maps/Vehicles.md").status_code == 200  # the map itself
    assert viewer.get("/api/notes/maps/People Hub.md").status_code == 404

    # links inside a visible note to invisible notes render as plain text, not links
    truck = viewer.get(f"/api/notes/{TRUCK}").json()
    html = truck["segments"][0]["html"]
    assert 'href="/notes/knowledge/Old Hatchback.md"' in html
    assert 'href="/notes/knowledge/Garden Project.md"' not in html
    assert "Garden Project" not in {o["title"] for o in truck["outgoing"]}
    rels = {r["relation"]: r["targets"] for r in truck["relations"]}
    assert rels["supersedes"][0]["path"] == HATCH
    assert rels["related_to"][0]["path"] is None  # Garden Project: shown as text only
    assert truck["diary"]["days"] == []  # no diary grant
    assert truck["backlinks_count"] == 2  # Old Hatchback and the Vehicles map; no diary, no Garden

    # backlinks
    bl = viewer.get(f"/api/notes/{TRUCK}/backlinks").json()["backlinks"]
    assert {b["path"] for b in bl} == {HATCH, "maps/Vehicles.md"}
    assert viewer.get(f"/api/notes/{ALICE}/backlinks").status_code == 404

    # search
    hits = {r["path"] for r in viewer.get("/api/search?q=truck").json()["results"]}
    assert TRUCK in hits
    assert viewer.get("/api/search?q=alice").json()["results"] == []
    assert viewer.get("/api/search?q=pumpkins").json()["results"] == []  # diary day not granted

    # graph: only granted nodes, edges between them
    g = viewer.get("/api/graph").json()
    ids = {n["id"] for n in g["nodes"]}
    assert ids == {TRUCK, HATCH, "maps/Vehicles.md"}
    assert all(e["source"] in ids and e["target"] in ids for e in g["edges"])
    assert any(e["kind"] == "relation:supersedes" for e in g["edges"])

    # maps, facets, explore, recent, diary
    maps = viewer.get("/api/maps").json()["maps"]
    assert [m["name"] for m in maps] == ["Vehicles"]
    assert maps[0]["member_count"] == 2
    assert viewer.get("/api/maps/People").status_code == 404
    table = viewer.get("/api/maps/Vehicles").json()["table"]
    assert {r["title"] for r in table["rows"]} == {"Kei Truck", "Old Hatchback"}
    f = viewer.get("/api/facets").json()
    assert {m["value"] for m in f["map"]} == {"Vehicles"}
    assert {t["value"] for t in f["type"]} == {"thing", "map"}
    assert viewer.get("/api/explore").json()["total"] == 3
    assert viewer.get("/api/explore?type=person").json()["total"] == 0
    assert {i["path"] for i in viewer.get("/api/recent").json()["items"]} == ids
    assert viewer.get("/api/diary/calendar?year=2026").json()["days"] == []
    assert viewer.get("/api/diary/2026-11-20").status_code == 404
    assert viewer.get("/api/diary/on-this-day?date=11-21").json()["days"] == []
    co = viewer.get(f"/api/explore/co-mentions?ids={TRUCK}&ids={ALICE}").json()
    assert co["ids"] == [TRUCK] and co["days"] == []


def test_folder_grant_reveals_diary_years(owner, viewer):
    grant(owner, viewer.user_id, "folder", "03-diary/2026")
    cal = viewer.get("/api/diary/calendar").json()
    assert cal["years"] == [2026]
    assert [d["date"] for d in cal["days"]] == ["2026-11-20", "2026-11-21", "2026-11-22"]
    assert viewer.get("/api/diary/2025-11-21").status_code == 404
    day = viewer.get("/api/diary/2026-11-21").json()
    assert day["linked"] == []  # the people and places are not granted
    assert "wikilink-unresolved" in day["segments"][0]["html"]
    assert day["summaries"]["month"] is not None
    otd = viewer.get("/api/diary/on-this-day?date=2026-11-21").json()
    assert otd["days"] == []  # 2025 and 2024 are outside the grant
    assert (
        viewer.get("/api/search?q=mulch").json()["results"][0]["path"].startswith("03-diary/2026")
    )
    g = viewer.get("/api/graph?scope=all&include_diary=true").json()
    assert {n["id"] for n in g["nodes"]} == {
        "03-diary/2026/11/2026-11-20.md",
        "03-diary/2026/11/2026-11-21.md",
        "03-diary/2026/11/2026-11-22.md",
    }
    # Co-mentions need the targets too: add People and the diary days become visible together.
    grant(owner, viewer.user_id, "map", "People")
    grant(owner, viewer.user_id, "map", "Projects")
    co = viewer.get(
        "/api/explore/co-mentions?ids=knowledge/Alice Example.md&ids=knowledge/Garden Project.md"
    ).json()
    assert [d["date"] for d in co["days"]] == ["2026-11-22", "2026-11-20"]
    assert "Kei Truck" not in {r["title"] for r in co["related"]}  # Vehicles not granted here


def test_map_grant_resolves_old_and_new_map_names(owner, viewer):
    """A grant saying "People" (the file is People Hub.md) reveals the map and its members;
    so does one saying "people hub" or the alias. The viewer never sees other maps."""
    for value in ("People", "people hub", "People map"):
        user = next(u for u in owner.get("/api/users").json() if u["id"] == viewer.user_id)
        for g in user["grants"]:
            owner.delete(f"/api/users/{viewer.user_id}/grants/{g['id']}")
        grant(owner, viewer.user_id, "map", value)
        assert viewer.get("/api/me").json()["scope"]["maps"] == [value]  # shown as configured
        assert viewer.get(f"/api/notes/{ALICE}").status_code == 200, value
        assert viewer.get("/api/notes/knowledge/Sam Example.md").status_code == 200, value
        assert viewer.get("/api/notes/maps/People Hub.md").status_code == 200, value
        assert viewer.get(f"/api/notes/{TRUCK}").status_code == 404, value
        maps = viewer.get("/api/maps").json()["maps"]
        assert [(m["name"], m["member_count"]) for m in maps] == [("People Hub", 3)], value
        assert viewer.get("/api/maps/People").status_code == 200, value
        assert viewer.get("/api/maps/People Hub").status_code == 200, value
        ids = {n["id"] for n in viewer.get("/api/graph").json()["nodes"]}
        assert ids == {
            ALICE,
            "knowledge/Bob Example.md",
            "knowledge/Sam Example.md",
            "maps/People Hub.md",
        }, value


def test_editor_is_also_default_deny(owner, server):
    from tests.api.conftest import EDITOR, login

    editor = login(server, EDITOR)
    uid = editor.get("/api/me").json()["id"]
    owner.patch(f"/api/users/{uid}", json={"role": "editor"})
    assert editor.get("/api/me").json()["role"] == "editor"
    assert editor.get(f"/api/notes/{ALICE}").status_code == 404
    grant(owner, uid, "folder", "knowledge")
    assert editor.get(f"/api/notes/{ALICE}").status_code == 200
    assert editor.get("/api/maps").json()["maps"] == []  # maps/ not granted


def test_grants_can_be_removed(owner, viewer):
    grant(owner, viewer.user_id, "map", "Vehicles")
    assert viewer.get(f"/api/notes/{TRUCK}").status_code == 200
    user = next(u for u in owner.get("/api/users").json() if u["id"] == viewer.user_id)
    for g in user["grants"]:
        assert owner.delete(f"/api/users/{viewer.user_id}/grants/{g['id']}").status_code == 204
    assert viewer.get(f"/api/notes/{TRUCK}").status_code == 404
