"""Search ranking, facets, explore filters, co-mentions, graph contract."""

from __future__ import annotations


def test_search_ranks_title_matches_first_and_prefix_matches(owner):
    results = owner.get("/api/search?q=alice").json()["results"]
    assert results[0]["path"] == "knowledge/Alice Example.md"
    assert "snippet" in results[0]
    results = owner.get("/api/search?q=ali").json()["results"]  # prefix + alias
    assert results[0]["path"] == "knowledge/Alice Example.md"
    results = owner.get("/api/search?q=kei tru").json()["results"]
    assert results[0]["path"] == "knowledge/Kei Truck.md"


def test_search_body_hits_and_underscore_files_rank_low(owner):
    results = owner.get("/api/search?q=mulch").json()["results"]
    assert "03-diary/2026/11/2026-11-20.md" in {r["path"] for r in results}
    results = owner.get("/api/search?q=zanzibar").json()["results"]
    assert [r["path"] for r in results] == ["03-diary/_state.md"]
    # A word in a normal note and in the state file: the normal note comes first.
    results = owner.get("/api/search?q=garden").json()["results"]
    paths = [r["path"] for r in results]
    assert paths.index("knowledge/Garden Project.md") < paths.index("03-diary/_state.md")


def test_search_handles_odd_input(owner):
    assert owner.get("/api/search?q=").json()["results"] == []
    assert owner.get('/api/search?q="(unbalanced').status_code == 200
    assert owner.get("/api/search?q=***").json()["results"] == []
    assert owner.get("/api/search?q=alice&type=event").json()["results"] == []
    assert [r["type"] for r in owner.get("/api/search?q=alice&type=place").json()["results"]] == [
        "place"
    ]
    assert owner.get("/api/search?q=pumpkins").json()["results"][0]["is_diary_day"]
    assert owner.get("/api/search?q=pumpkins&include_diary=false").json()["results"] == []


def test_facets(owner):
    f = owner.get("/api/facets").json()
    types = {t["value"]: t["count"] for t in f["type"]}
    assert types["person"] == 3 and types["map"] == 17
    assert "diary" in types  # diary days count as a type
    maps = {m["value"]: m["count"] for m in f["map"]}
    # Explore's map chips carry the map's title, whichever name the notes used.
    assert maps["People Hub"] == 3 and maps["Vehicles"] == 2
    assert maps["Health Hub"] == 2 and "People" not in maps and "Health" not in maps
    tags = {t["value"]: t["count"] for t in f["tag"]}
    assert tags["vehicle/kei-truck"] == 1
    statuses = {s["value"]: s["count"] for s in f["status"]}
    assert statuses["superseded"] == 1
    years = {y["value"] for y in f["year"]}
    assert {2026, 2025, 2024} <= years


def test_explore_filters(owner):
    r = owner.get("/api/explore?type=person").json()
    assert r["total"] == 3
    r = owner.get("/api/explore?map=Vehicles&status=superseded").json()
    assert [i["title"] for i in r["items"]] == ["Old Hatchback"]
    # The map filter takes any of the map's names, case-insensitively.
    for name in ("People Hub", "People", "people", "People map"):
        r = owner.get(f"/api/explore?map={name}").json()
        assert r["total"] == 3, name
        assert {i["title"] for i in r["items"]} == {"Alice Example", "Bob Example", "Sam Example"}
    assert owner.get("/api/explore?map=Nope").json()["total"] == 0
    r = owner.get("/api/explore?tag=vehicle").json()  # hierarchical prefix
    assert {i["title"] for i in r["items"]} == {"Kei Truck", "Old Hatchback"}
    r = owner.get("/api/explore?from=2026-11-01&to=2026-11-30&include_diary=true").json()
    assert {i["path"] for i in r["items"]} >= {
        "03-diary/2026/11/2026-11-20.md",
        "knowledge/Alice Example.md",
    }
    r = owner.get("/api/explore?sort=title&limit=2&offset=1").json()
    assert len(r["items"]) == 2 and r["total"] > 2
    r = owner.get("/api/explore").json()
    paths = {i["path"] for i in r["items"]}
    assert "03-diary/_state.md" not in paths and "templates/knowledge.md" not in paths


def test_co_mentions(owner):
    r = owner.get(
        "/api/explore/co-mentions?ids=knowledge/Alice Example.md&ids=knowledge/Garden Project.md"
    ).json()
    assert [d["date"] for d in r["days"]] == ["2026-11-22", "2026-11-20"]
    related = {x["title"]: x["days"] for x in r["related"]}
    assert related["Kei Truck"] == 1
    assert "Alice Example" not in related and "Garden Project" not in related
    assert "2026-11-21" not in related  # diary days are not "related notes"
    r = owner.get(
        "/api/explore/co-mentions?ids=knowledge/Alice Example.md&ids=knowledge/Hiking.md"
    ).json()
    assert r["days"] == []
    assert owner.get("/api/explore/co-mentions").json() == {"days": [], "related": [], "ids": []}


def test_graph_contract(owner):
    g = owner.get("/api/graph").json()
    assert g["scope"] == "default" and g["include_diary"] is False
    ids = {n["id"] for n in g["nodes"]}
    assert "knowledge/Kei Truck.md" in ids and "maps/Vehicles.md" in ids
    assert "03-diary/_state.md" not in ids and "templates/knowledge.md" not in ids
    assert not any(i.startswith("03-diary/") for i in ids)
    alice = next(n for n in g["nodes"] if n["id"] == "knowledge/Alice Example.md")
    assert alice["maps"] == ["People Hub", "Family"]  # resolved, so Drift's map filter matches
    sam = next(n for n in g["nodes"] if n["id"] == "knowledge/Sam Example.md")
    assert sam["maps"] == ["People Hub", "Family"]  # "People" and "People Hub" counted once
    node = next(n for n in g["nodes"] if n["id"] == "knowledge/Kei Truck.md")
    assert set(node) == {
        "id",
        "title",
        "type",
        "maps",
        "status",
        "size_words",
        "degree",
        "summary_short",
        "updated",
    }
    assert node["degree"] > 0
    kinds = {e["kind"] for e in g["edges"]}
    assert {"inline", "category", "relation:supersedes"} <= kinds
    edge_ids = {e["source"] for e in g["edges"]} | {e["target"] for e in g["edges"]}
    assert edge_ids <= ids
    assert all(e["source"] != e["target"] for e in g["edges"])

    k = owner.get("/api/graph?scope=knowledge").json()
    assert all(n["id"].startswith("knowledge/") for n in k["nodes"])
    a = owner.get("/api/graph?scope=all&include_diary=true").json()
    a_ids = {n["id"] for n in a["nodes"]}
    assert "03-diary/2026/11/2026-11-20.md" in a_ids and "01-about-me/people.md" in a_ids
    assert "03-diary/_state.md" not in a_ids and "templates/knowledge.md" not in a_ids
    assert owner.get("/api/graph?scope=bogus").status_code == 422


def test_graph_layout_roundtrip(owner, viewer):
    empty = owner.get("/api/graph/layout").json()
    assert empty["positions"] == {} or isinstance(empty["positions"], dict)
    body = {
        "positions": {
            "knowledge/Kei Truck.md": [1, 2, 3],
            "knowledge/Alice Example.md": [0, 0, 1.5],
        }
    }
    resp = owner.put("/api/graph/layout", json=body)
    assert resp.status_code == 200 and resp.json()["node_count"] == 2
    got = owner.get("/api/graph/layout").json()
    assert got["positions"]["knowledge/Kei Truck.md"] == [1, 2, 3]
    bad = owner.put("/api/graph/layout", json={"positions": {"x": [1, 2]}})
    assert bad.status_code == 422
    # A viewer only receives positions for nodes in their scope.
    assert viewer.get("/api/graph/layout").json()["positions"] == {}
