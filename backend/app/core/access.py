"""Who may see which notes.

The owner sees everything. Everyone else is default-deny: a note is visible only through a grant
on one of its maps or on a folder prefix of its path. An API key with the `ambient` scope sees
the owner-configured ambient scope (folders, minus notes in excluded maps). Every index query
applies `AccessScope.sql()` so scoping is enforced in SQL, not in Python afterwards.

Map names in grants and in the ambient scope are resolved against the index's `map_names` table
(see app.vault.maps), so "Health" keeps covering the map now titled "Health Hub" and vice versa.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import Setting, User
from app.vault.maps import MapNames, norm

AMBIENT_SCOPE_KEY = "ambient_scope"
DEFAULT_AMBIENT_SCOPE: dict[str, list[str]] = {
    "folders": ["knowledge", "maps"],
    "maps": [],
    "exclude_maps": ["Health", "Money", "Documents"],
}


def normalise_folder(value: str) -> str:
    return value.strip().strip("/").replace("\\", "/")


def _map_match(nm: str, names: tuple[str, ...]) -> tuple[str, list[Any]]:
    """`names` (as configured) name a note_maps row aliased `nm`: through the map_names table
    when a map note answers to the name, or directly for categories without a map note."""
    keys = [k for k in (norm(n) for n in names) if k]
    if not keys:
        return "0", []
    marks = ",".join("?" * len(keys))
    sql = (
        f"({nm}.key IN (SELECT mn.title_key FROM map_names mn WHERE mn.key IN ({marks})) "
        f"OR {nm}.key IN ({marks}))"
    )
    return sql, [*keys, *keys]


@dataclass(frozen=True)
class AccessScope:
    all: bool = False
    folders: tuple[str, ...] = ()
    maps: tuple[str, ...] = ()
    exclude_maps: tuple[str, ...] = ()

    @property
    def is_empty(self) -> bool:
        return not self.all and not self.folders and not self.maps

    def sql(self, alias: str = "n") -> tuple[str, list[Any]]:
        """A WHERE fragment over the notes table aliased `alias`, with its parameters."""
        params: list[Any] = []
        if self.all:
            include = "1"
        elif self.is_empty:
            include = "0"
        else:
            parts: list[str] = []
            for folder in self.folders:
                prefix = normalise_folder(folder) + "/"
                parts.append(f"substr({alias}.path, 1, {len(prefix)}) = ?")
                params.append(prefix)
            if self.maps:
                match, match_params = _map_match("nm", self.maps)
                parts.append(
                    f"EXISTS (SELECT 1 FROM note_maps nm WHERE nm.path = {alias}.path AND {match})"
                )
                params.extend(match_params)
            include = "(" + " OR ".join(parts) + ")"
        if self.exclude_maps:
            match, match_params = _map_match("nx", self.exclude_maps)
            exclude = (
                f"NOT EXISTS (SELECT 1 FROM note_maps nx WHERE nx.path = {alias}.path AND {match})"
            )
            params.extend(match_params)
            return f"({include} AND {exclude})", params
        return include, params

    def allows(self, path: str, maps: list[str], names: MapNames | None = None) -> bool:
        """Python twin of sql(), for rows already in hand. `names` resolves map names the way
        the index does; without it names compare case-insensitively as written."""
        key = names.key if names else norm
        note_maps = {key(m) for m in maps}
        if note_maps & {key(m) for m in self.exclude_maps}:
            return False
        if self.all:
            return True
        for folder in self.folders:
            if path.startswith(normalise_folder(folder) + "/"):
                return True
        return bool(note_maps & {key(m) for m in self.maps})

    def as_dict(self) -> dict[str, Any]:
        return {
            "all": self.all,
            "folders": list(self.folders),
            "maps": list(self.maps),
            "exclude_maps": list(self.exclude_maps),
        }


ALL_ACCESS = AccessScope(all=True)
NO_ACCESS = AccessScope()


def scope_for_user(user: User) -> AccessScope:
    if user.role == "owner":
        return ALL_ACCESS
    folders = tuple(normalise_folder(g.value) for g in user.grants if g.kind == "folder")
    maps = tuple(g.value.strip() for g in user.grants if g.kind == "map")
    return AccessScope(folders=folders, maps=maps)


def ambient_scope_setting(db: Session) -> dict[str, list[str]]:
    row = db.get(Setting, AMBIENT_SCOPE_KEY)
    if row is None:
        return dict(DEFAULT_AMBIENT_SCOPE)
    try:
        data = json.loads(row.value)
    except json.JSONDecodeError:
        return dict(DEFAULT_AMBIENT_SCOPE)
    return {
        "folders": [normalise_folder(f) for f in data.get("folders", []) if f],
        "maps": [str(m) for m in data.get("maps", []) if m],
        "exclude_maps": [str(m) for m in data.get("exclude_maps", []) if m],
    }


def save_ambient_scope(db: Session, data: dict[str, list[str]]) -> dict[str, list[str]]:
    clean = {
        "folders": [normalise_folder(f) for f in data.get("folders", []) if f],
        "maps": [str(m).strip() for m in data.get("maps", []) if str(m).strip()],
        "exclude_maps": [str(m).strip() for m in data.get("exclude_maps", []) if str(m).strip()],
    }
    row = db.get(Setting, AMBIENT_SCOPE_KEY)
    if row is None:
        row = Setting(key=AMBIENT_SCOPE_KEY, value=json.dumps(clean))
        db.add(row)
    else:
        row.value = json.dumps(clean)
    db.flush()
    return clean


def ambient_scope(db: Session) -> AccessScope:
    data = ambient_scope_setting(db)
    return AccessScope(
        folders=tuple(data["folders"]),
        maps=tuple(data["maps"]),
        exclude_maps=tuple(data["exclude_maps"]),
    )


@dataclass
class Principal:
    """The caller: a signed-in user (session cookie) or an API key acting for its user."""

    user: User
    scope: AccessScope
    kind: str = "session"  # session | api_key
    api_key_scope: str | None = None
    features: frozenset[str] = field(default_factory=frozenset)

    @property
    def is_owner(self) -> bool:
        return self.kind == "session" and self.user.role == "owner"

    def can(self, feature: str) -> bool:
        return self.kind == "session" or feature in self.features


# Features an API-key scope may call. Session users may call everything (role permitting).
API_KEY_FEATURES: dict[str, frozenset[str]] = {
    "ambient": frozenset({"me", "graph", "layout:read", "note:summary", "recent", "maps:list"}),
}
