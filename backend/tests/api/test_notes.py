"""Note payloads: rendered body, relations, observations, Bases views, backlinks, maps, diary."""

from __future__ import annotations


def test_note_payload_shape(owner):
    resp = owner.get("/api/notes/knowledge/Alice Example.md")
    assert resp.status_code == 200
    n = resp.json()
    assert n["title"] == "Alice Example"
    assert n["type"] == "person"
    assert n["maps"] == ["People", "Family"]
    assert n["aliases"] == ["Ali", "A. Example"]
    assert n["properties"]["relationship"] == "sister"
    assert n["segments"][0]["kind"] == "html"
    html = n["segments"][0]["html"]
    assert 'class="wikilink"' in html and "Example Town" in html
    assert "## Observations" not in html and "<h2>Relations</h2>" not in html
    rels = {r["relation"]: [t["title"] for t in r["targets"]] for r in n["relations"]}
    assert rels["family_of"] == ["Sam Example"]
    assert rels["lives_in"] == ["Example Town"]
    obs = {o["category"]: o["items"] for o in n["observations"]}
    assert "Prefers tea to coffee" in obs["preference"]
    # Bases pattern 1: diary days mentioning Alice, newest first, with the sentence.
    dates = [d["date"] for d in n["diary"]["days"]]
    assert dates == ["2026-11-22", "2026-11-21", "2026-11-20", "2024-11-21"]
    nov20 = next(d for d in n["diary"]["days"] if d["date"] == "2026-11-20")
    assert any("hardware store" in m for m in nov20["mentions"])
    assert n["backlinks_count"] >= 6
    outgoing = {o["path"] for o in n["outgoing"]}
    assert "knowledge/Kei Truck.md" in outgoing and "maps/People Hub.md" in outgoing
    assert n["unresolved"] == []


def test_note_path_without_extension_and_missing_note(owner):
    assert owner.get("/api/notes/knowledge/Alice Example").status_code == 200
    assert owner.get("/api/notes/knowledge/Nope.md").status_code == 404
    assert owner.get("/api/notes/../../etc/passwd").status_code == 404


def test_backlinks_carry_context(owner):
    resp = owner.get("/api/notes/knowledge/Kei Truck.md/backlinks")
    assert resp.status_code == 200
    links = {b["path"]: b for b in resp.json()["backlinks"]}
    assert "03-diary/2026/11/2026-11-20.md" in links
    assert any("hardware store" in c for c in links["03-diary/2026/11/2026-11-20.md"]["contexts"])
    assert "relation:supersedes" not in links.get("knowledge/Old Hatchback.md", {}).get("kinds", [])
    assert "relation:uses" in links["knowledge/Garden Project.md"]["kinds"]
    # Diary days come first, newest first.
    first = resp.json()["backlinks"][0]
    assert first["is_diary_day"]


def test_unresolved_and_alias_links_render(owner):
    n = owner.get("/api/notes/knowledge/Mystery Gadget.md").json()
    html = n["segments"][0]["html"]
    assert "wikilink-unresolved" in html and "Nobody Here" in html
    assert 'href="/diary/2026-11-20"' in html
    assert html.count('href="/notes/knowledge/Alice Example.md"') == 3
    assert n["unresolved"] == ["Nobody Here"]


def test_map_page_has_curated_content_and_the_table(owner):
    resp = owner.get("/api/maps/Vehicles")
    assert resp.status_code == 200
    m = resp.json()
    assert m["title"] == "Vehicles"
    assert m["segments"][0]["kind"] == "html"
    assert m["segments"][-1]["kind"] == "base"
    table = m["table"]
    assert table["kind"] == "map_table"
    assert table["columns"] == ["file.name", "model", "status", "updated"]
    rows = {r["title"]: r for r in table["rows"]}
    assert set(rows) == {"Kei Truck", "Old Hatchback"}
    assert rows["Kei Truck"]["cells"]["model"] == "Suzuki Carry"
    assert rows["Old Hatchback"]["cells"]["status"] == "superseded"
    assert owner.get("/api/maps/vehicles").status_code == 200  # case-insensitive
    assert owner.get("/api/maps/Nope").status_code == 404


def test_unsupported_base_shows_raw_yaml(owner):
    m = owner.get("/api/maps/Recently changed by AI").json()
    base = next(b for b in m["bases"] if b["kind"] == "unsupported")
    assert 'source == "ai-compiled"' in base["raw"]


def test_maps_list_with_member_counts(owner):
    maps = {m["name"]: m for m in owner.get("/api/maps").json()["maps"]}
    assert maps["Vehicles"]["member_count"] == 2
    # The notes say "People" (and Sam says both "People" and "People Hub"): three members.
    assert maps["People Hub"]["member_count"] == 3
    assert maps["Health Hub"]["member_count"] == 2  # one note says Health, one Health Hub
    assert "People" not in maps
    assert "Index" in maps


def test_map_page_resolves_old_and_new_names(owner):
    """/maps/People (old name, as the chips link), /maps/People Hub and the alias all work."""
    for name in ("People", "People Hub", "people hub", "People map"):
        resp = owner.get(f"/api/maps/{name}")
        assert resp.status_code == 200, name
        m = resp.json()
        assert m["path"] == "maps/People Hub.md"
        # The map's own Bases block still says link("People"); the table resolves it.
        assert {r["title"] for r in m["table"]["rows"]} == {
            "Alice Example",
            "Bob Example",
            "Sam Example",
        }
    assert owner.get("/api/maps/Nope Hub").status_code == 404


def test_diary_calendar_day_and_on_this_day(owner):
    cal = owner.get("/api/diary/calendar?year=2026").json()
    assert cal["years"] == [2026, 2025, 2024]
    assert [d["date"] for d in cal["days"]] == ["2026-11-20", "2026-11-21", "2026-11-22"]
    assert all(d["word_count"] > 0 for d in cal["days"])
    default = owner.get("/api/diary/calendar").json()
    assert default["year"] == 2026

    day = owner.get("/api/diary/2026-11-21").json()
    assert day["heading"] == "Saturday, November 21, 2026"
    assert day["prev"] == "2026-11-20" and day["next"] == "2026-11-22"
    assert day["summaries"]["month"]["path"] == "03-diary/2026/11/_month-summary.md"
    assert day["summaries"]["year"]["path"] == "03-diary/2026/_year-summary.md"
    linked = {o["title"] for o in day["linked"]}
    assert {"Example Town", "Bob Example", "Alice Example", "Harvest Fair 2026"} <= linked
    assert 'href="/notes/03-diary/2026/11/_month-summary.md"' in day["segments"][0]["html"]
    assert owner.get("/api/diary/2026-11-23").status_code == 404
    assert owner.get("/api/diary/not-a-date").status_code == 422

    otd = owner.get("/api/diary/on-this-day?date=2026-11-21").json()
    assert [d["date"] for d in otd["days"]] == ["2025-11-21", "2024-11-21"]
    otd = owner.get("/api/diary/on-this-day?date=11-21").json()
    assert [d["date"] for d in otd["days"]] == ["2026-11-21", "2025-11-21", "2024-11-21"]


def test_recent_excludes_underscore_templates_and_diary_by_default(owner):
    items = owner.get("/api/recent?limit=100").json()["items"]
    paths = [i["path"] for i in items]
    assert "03-diary/_state.md" not in paths
    assert "templates/knowledge.md" not in paths
    assert not any(p.startswith("03-diary/2026/11/2026") for p in paths)
    assert paths[0] in (
        "knowledge/Alice Example.md",
        "knowledge/Garden Project.md",
        "maps/Recently changed by AI.md",
    )
    with_diary = owner.get("/api/recent?include_diary=true").json()["items"]
    assert any(i["is_diary_day"] for i in with_diary)


def test_health_reports_the_index(owner):
    h = owner.get("/api/health").json()
    assert h["index"]["built"] is True
    assert h["index"]["notes"] == 48
    assert h["index"]["build_seconds"] < 5


def test_owner_can_force_a_rebuild(owner):
    resp = owner.post("/api/admin/rebuild")
    assert resp.status_code == 200
    assert resp.json()["index"]["notes"] == 48
