"""Build the full note payload: rendered body, structured sections, resolved Bases views."""

from __future__ import annotations

import sqlite3
from typing import Any

from fastapi import HTTPException, status

from app.config import settings
from app.core.access import AccessScope
from app.services import queries
from app.vault.parser import ParsedNote, parse_note
from app.vault.render import render_segments


def read_vault_note(path: str) -> ParsedNote:
    """Read and parse a note by its index path. Only paths from the index reach here."""
    file = settings.vault_path / path
    try:
        if not file.resolve().is_relative_to(settings.vault_path):
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Note not found")
        text = file.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:  # deleted between index and request
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Note not found") from exc
    return parse_note(path, text)


def resolve_base(
    conn: sqlite3.Connection, scope: AccessScope, note_path: str, base: dict[str, Any]
) -> dict[str, Any]:
    kind = base["kind"]
    if kind == "diary_backlinks":
        descending = all(s.get("direction", "DESC").upper() == "DESC" for s in base["sort"])
        return {
            "kind": kind,
            "name": base.get("name"),
            "days": queries.diary_mentions(conn, scope, note_path, descending=descending),
        }
    if kind == "map_table":
        table = queries.map_table(
            conn, scope, base["map_name"], base.get("order") or [], base.get("sort")
        )
        return {"kind": kind, "name": base.get("name"), **table}
    return {"kind": "unsupported", "name": base.get("name"), "raw": base["raw"]}


def note_payload(
    conn: sqlite3.Connection,
    scope: AccessScope,
    row: sqlite3.Row,
    *,
    summary_only: bool = False,
) -> dict[str, Any]:
    meta = queries.row_to_note(row, full=True)
    if summary_only:
        return meta
    path = meta["path"]
    parsed = read_vault_note(path)
    targets = queries.visible_link_targets(conn, scope, path)

    def resolve(target: str) -> str | None:
        hit = targets.get(queries._norm(target))
        return hit["path"] if hit else None

    def resolve_path(candidate: str) -> str | None:
        return candidate if queries.note_exists(conn, candidate) else None

    segments = render_segments(parsed, resolve=resolve, resolve_path=resolve_path)
    bases = [
        resolve_base(
            conn,
            scope,
            path,
            {
                "kind": b.kind,
                "map_name": b.map_name,
                "order": b.order,
                "sort": b.sort,
                "name": b.name,
                "raw": b.raw,
            },
        )
        for b in parsed.bases
    ]
    diary = next((b for b in bases if b["kind"] == "diary_backlinks"), None)
    if diary is None and not parsed.is_diary_day and parsed.folder == "knowledge":
        diary = {
            "kind": "diary_backlinks",
            "name": None,
            "days": queries.diary_mentions(conn, scope, path),
        }
    outgoing, unresolved = queries.outgoing_links(conn, scope, path)
    backlinks = queries.backlinks(conn, scope, path)
    meta.update(
        {
            "segments": segments,
            "bases": bases,
            "relations": queries.relations_grouped(conn, scope, path),
            "observations": queries.observations_grouped(conn, path),
            "diary": diary,
            "outgoing": outgoing,
            "unresolved": unresolved,
            "backlinks_count": len(backlinks),
        }
    )
    return meta
