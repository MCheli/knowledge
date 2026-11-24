"""Resolve wikilink targets to vault paths the way Obsidian does.

Order: exact path (with or without .md), file basename (case-insensitive), then front-matter
aliases (case-insensitive). Dates like [[2026-11-20]] resolve to the diary day by basename.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import PurePosixPath


def _norm(value: str) -> str:
    return " ".join(value.strip().lower().split())


class LinkResolver:
    def __init__(self) -> None:
        self._by_basename: dict[str, str] = {}
        self._by_path: dict[str, str] = {}
        self._by_alias: dict[str, str] = {}

    @classmethod
    def build(cls, notes: Iterable[tuple[str, list[str]]]) -> LinkResolver:
        """notes: iterable of (path, aliases). Earlier (sorted) paths win on duplicates."""
        r = cls()
        pending_aliases: list[tuple[str, str]] = []
        for path, aliases in sorted(notes, key=lambda n: (len(n[0]), n[0])):
            stem = PurePosixPath(path).stem
            r._by_basename.setdefault(_norm(stem), path)
            no_ext = path[:-3] if path.endswith(".md") else path
            r._by_path.setdefault(_norm(no_ext), path)
            for alias in aliases:
                pending_aliases.append((_norm(alias), path))
        for alias, path in pending_aliases:
            r._by_alias.setdefault(alias, path)
        return r

    def resolve(self, target: str) -> str | None:
        key = _norm(target)
        if not key:
            return None
        if key.endswith(".md"):
            key = key[:-3]
        if "/" in key:
            hit = self._by_path.get(key.lstrip("/"))
            if hit:
                return hit
            key = key.rsplit("/", 1)[-1]
        hit = self._by_basename.get(key)
        if hit:
            return hit
        return self._by_alias.get(key)

    def __len__(self) -> int:
        return len(self._by_path)
