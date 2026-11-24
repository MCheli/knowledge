"""Resolving the names notes use for maps: file name, title, heading, aliases, with/without Hub."""

from __future__ import annotations

from app.core.access import AccessScope
from app.vault.maps import MapNames, MapNote, name_keys, norm, strip_hub

PEOPLE = MapNote("maps/People Hub.md", "People Hub", "People", ("People map",))
HEALTH = MapNote("maps/Health Hub.md", "Health Hub", "Health", ())
WORK = MapNote("maps/Work Hub.md", "Work Hub", "Work", ())
VEHICLES = MapNote("maps/Vehicles.md", "Vehicles", "Vehicles", ("Cars",))


def test_norm_and_hub_stripping():
    assert norm("  People   Hub ") == "people hub"
    assert strip_hub("people hub") == "people"
    assert strip_hub("people") is None
    assert strip_hub("hub") is None  # a map actually called "Hub" keeps its name
    assert name_keys("People Hub", "People map", "", None) == ["people hub", "people", "people map"]


def test_resolves_every_name_of_a_map_case_insensitively():
    names = MapNames.from_maps([PEOPLE, HEALTH, WORK, VEHICLES])
    for value in ("People", "people", "PEOPLE HUB", "People Hub", "People map", " people  map "):
        assert names.resolve(value) == "People Hub", value
        assert names.path_for(value) == "maps/People Hub.md", value
    assert names.resolve("Cars") == "Vehicles"  # alias
    assert names.resolve("vehicles") == "Vehicles"  # title / file name
    assert names.resolve("Work") == "Work Hub"  # old name = new name minus " Hub"
    assert names.key("People") == names.key("People Hub") == "people hub"
    assert len(names) == 4


def test_unknown_names_pass_through_stripped():
    names = MapNames.from_maps([PEOPLE])
    assert names.resolve("  Friends ") == "Friends"
    assert names.path_for("Friends") is None
    assert names.find("") is None
    assert names.key("friends") == "friends"


def test_both_forms_count_once():
    names = MapNames.from_maps([PEOPLE, HEALTH])
    assert names.resolve_all(["People", "People Hub", "Family", "people map", "family"]) == [
        "People Hub",
        "Family",
    ]
    assert names.resolve_all([]) == []


def test_exact_names_beat_derived_ones():
    """A map really titled "People" wins "People" over the Hub-less form of "People Hub"; a
    heading only names a map when no title or file name already does."""
    plain = MapNote("maps/People.md", "People", "Everyone", ())
    names = MapNames.from_maps([PEOPLE, plain])
    assert names.resolve("People") == "People"
    assert names.resolve("People Hub") == "People Hub"
    assert names.resolve("Everyone") == "People"
    # Same heading on two maps: the title/file name layer never loses to a heading.
    other = MapNote("maps/Friends Hub.md", "Friends Hub", "People", ())
    names = MapNames.from_maps([other, PEOPLE])
    assert names.resolve("People") == "People Hub"  # Hub-less title beats a stray heading
    assert names.resolve("Friends") == "Friends Hub"


def test_from_notes_takes_only_maps_in_the_maps_folder():
    class Note:
        def __init__(self, path, title, type_, folder, heading=None, aliases=()):
            self.path, self.title, self.type, self.folder = path, title, type_, folder
            self.heading, self.aliases = heading, list(aliases)

    names = MapNames.from_notes(
        [
            Note("maps/People Hub.md", "People Hub", "map", "maps", "People"),
            Note("knowledge/People.md", "People", "topic", "knowledge"),
            Note("01-about-me/people.md", "people", "map", "01-about-me"),
        ]
    )
    assert names.resolve("People") == "People Hub"
    assert len(names) == 1


def test_rows_round_trip_through_the_index_table():
    import sqlite3

    names = MapNames.from_maps([PEOPLE, VEHICLES])
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE map_names (key TEXT PRIMARY KEY, path TEXT, title TEXT, title_key TEXT)"
    )
    conn.executemany("INSERT INTO map_names VALUES (?,?,?,?)", names.rows())
    loaded = MapNames.load(conn)
    assert loaded.resolve("people map") == "People Hub"
    assert loaded.resolve("cars") == "Vehicles"
    assert loaded.path_for("People") == "maps/People Hub.md"
    bare = sqlite3.connect(":memory:")
    bare.row_factory = sqlite3.Row
    assert MapNames.load(bare).resolve("People") == "People"  # no table: names pass through


def test_access_scope_allows_resolves_map_names():
    names = MapNames.from_maps([PEOPLE, HEALTH])
    ambient = AccessScope(folders=("knowledge",), exclude_maps=("Health", "Money"))
    assert ambient.allows("knowledge/Kei Truck.md", ["Vehicles"], names)
    assert not ambient.allows("knowledge/Blood Pressure Log.md", ["Health"], names)
    assert not ambient.allows("knowledge/Allergy List.md", ["Health Hub"], names)
    assert not ambient.allows("knowledge/Budget.md", ["money"], names)  # no map note: by name
    grant = AccessScope(maps=("people",))
    assert grant.allows("knowledge/Alice.md", ["People Hub"], names)
    assert grant.allows("knowledge/Alice.md", ["People"], names)
    assert not grant.allows("knowledge/Alice.md", ["Family"], names)
    assert grant.allows("knowledge/Alice.md", ["PEOPLE"])  # without names: case-insensitive
    assert not grant.allows("knowledge/Alice.md", ["People Hub"])  # ...but no Hub resolution
