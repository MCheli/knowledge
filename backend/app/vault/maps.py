"""Resolve the names notes use for maps to the map notes themselves.

The notes restructure renamed the map files (maps/People.md became maps/People Hub.md, title
"People Hub", first heading "People", alias "People map") while the notes kept saying
`categories: ["[[People]]"]`, grants still say "People" and the ambient scope still excludes
"Health". Every place a note's map value is matched to a map goes through `MapNames`: a map is
found by its file name, title, first heading or any alias, and by each of those with a trailing
" Hub" removed, case-insensitively. Values naming either form resolve to the same map, so a note
listing both counts once.

The index stores the resolved (canonical) map title in `note_maps` and the lookup table in
`map_names`, so SQL scoping can resolve configured names with a subquery (see AccessScope.sql).
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import PurePosixPath

MAPS_FOLDER = "maps"
HUB_SUFFIX = " hub"


def norm(value: object) -> str:
    """The comparison key for a name: lower-cased, whitespace collapsed; None is empty."""
    if value is None:
        return ""
    return " ".join(str(value).strip().lower().split())


def strip_hub(key: str) -> str | None:
    """'people hub' -> 'people'; None when the key has no Hub suffix."""
    if key.endswith(HUB_SUFFIX) and len(key) > len(HUB_SUFFIX):
        return key[: -len(HUB_SUFFIX)].strip() or None
    return None


def name_keys(*names: object) -> list[str]:
    """Every key a map is known by, given some of its names: each name and its Hub-less form."""
    keys: list[str] = []
    for name in names:
        key = norm(name)
        if not key:
            continue
        for variant in (key, strip_hub(key)):
            if variant and variant not in keys:
                keys.append(variant)
    return keys


@dataclass(frozen=True)
class MapNote:
    path: str
    title: str
    heading: str | None = None
    aliases: tuple[str, ...] = ()

    @property
    def basename(self) -> str:
        return PurePosixPath(self.path).stem


class MapNames:
    """key -> map note. Build it from parsed notes at index time or load it from the index."""

    def __init__(self) -> None:
        self._by_key: dict[str, MapNote] = {}

    # --- construction ------------------------------------------------------------------------

    @classmethod
    def from_maps(cls, maps: Iterable[MapNote]) -> MapNames:
        """Stronger names win when two maps claim the same one: a map's title and file name
        (exact, then with " Hub" removed: the old file name) beat its first heading, which
        beats its aliases; Hub-less headings and aliases come last."""
        ordered = sorted(maps, key=lambda m: (m.path.lower(), m.path))

        def identity(m: MapNote) -> tuple[str, ...]:
            return (m.title, m.basename)

        def heading(m: MapNote) -> tuple[str, ...]:
            return (m.heading,) if m.heading else ()

        def aliases(m: MapNote) -> tuple[str, ...]:
            return tuple(m.aliases)

        passes: list[tuple[Callable[[MapNote], tuple[str, ...]], bool]] = [
            (identity, False),
            (identity, True),
            (heading, False),
            (aliases, False),
            (heading, True),
            (aliases, True),
        ]
        names = cls()
        for layer, hubless in passes:
            for m in ordered:
                for name in layer(m):
                    key = norm(name)
                    if hubless:
                        key = strip_hub(key) or ""
                    if key:
                        names._by_key.setdefault(key, m)
        return names

    @classmethod
    def from_notes(cls, notes: Iterable[object]) -> MapNames:
        """From ParsedNote objects (duck-typed): the maps are the `type: map` notes in maps/."""
        return cls.from_maps(
            MapNote(n.path, n.title, n.heading, tuple(n.aliases))  # type: ignore[attr-defined]
            for n in notes
            if getattr(n, "type", None) == "map" and getattr(n, "folder", None) == MAPS_FOLDER
        )

    @classmethod
    def load(cls, conn: sqlite3.Connection) -> MapNames:
        names = cls()
        try:
            rows = conn.execute("SELECT key, path, title FROM map_names").fetchall()
        except sqlite3.OperationalError:  # an index built before the table existed
            return names
        for row in rows:
            names._by_key[row["key"]] = MapNote(row["path"], row["title"])
        return names

    def rows(self) -> list[tuple[str, str, str, str]]:
        """(key, path, title, title_key) for the map_names table."""
        return [(k, m.path, m.title, norm(m.title)) for k, m in sorted(self._by_key.items())]

    # --- lookups -----------------------------------------------------------------------------

    def find(self, value: object) -> MapNote | None:
        return self._by_key.get(norm(value))

    def resolve(self, value: object) -> str:
        """The map's title for any of its names; an unknown value comes back stripped."""
        hit = self.find(value)
        return hit.title if hit else str(value).strip()

    def key(self, value: object) -> str:
        """The comparison key of the resolved name."""
        return norm(self.resolve(value))

    def path_for(self, value: object) -> str | None:
        hit = self.find(value)
        return hit.path if hit else None

    def resolve_all(self, values: Iterable[object]) -> list[str]:
        """Resolve every value, keeping order and dropping names of the same map."""
        out: list[str] = []
        seen: set[str] = set()
        for value in values:
            resolved = self.resolve(value)
            key = norm(resolved)
            if key and key not in seen:
                seen.add(key)
                out.append(resolved)
        return out

    def __len__(self) -> int:
        return len({m.path for m in self._by_key.values()})
