"""Read queries over the SQLite index. Every function takes the caller's AccessScope.

Scoping is applied inside the SQL (`scope.sql()`), including on the far end of links, so a
viewer never learns about a note outside their grants through search, backlinks, graph edges,
co-mentions or diary chips.
"""

from __future__ import annotations

import html
import json
import re
import sqlite3
from typing import Any

from app.core.access import AccessScope
from app.vault.maps import MapNames
from app.vault.parser import DIARY_FOLDER

_NOTE_FIELDS = (
    "path, basename, folder, title, heading, type, status, updated, date, year, "
    "is_diary_day, is_underscore, maps, tags, aliases, properties, summary, summary_short, "
    "word_count, mtime, size, front_matter_error"
)
# Every query aliases the notes table as `n`.
NOTE_COLUMNS = ", ".join("n." + c.strip() for c in _NOTE_FIELDS.split(","))

EXCLUDED_FOLDERS = ("templates",)

# FTS5's snippet() returns the note's raw text with the match wrapped in these two control
# characters; escape_snippet() escapes the text and only then turns them into <mark> tags, so the
# frontend can render the snippet as HTML without a note's own markup coming through.
_SNIPPET_OPEN = "\x02"
_SNIPPET_CLOSE = "\x03"


def escape_snippet(raw: str | None) -> str | None:
    """HTML for a search snippet: the note text escaped, the match wrapped in <mark>."""
    if raw is None:
        return None
    return (
        html.escape(raw, quote=False)
        .replace(_SNIPPET_OPEN, "<mark>")
        .replace(_SNIPPET_CLOSE, "</mark>")
    )


def row_to_note(row: sqlite3.Row, *, full: bool = False) -> dict[str, Any]:
    d = {
        "path": row["path"],
        "title": row["title"],
        "heading": row["heading"],
        "type": row["type"],
        "status": row["status"],
        "updated": row["updated"],
        "date": row["date"],
        "folder": row["folder"],
        "maps": json.loads(row["maps"]),
        "tags": json.loads(row["tags"]),
        "summary_short": row["summary_short"],
        "word_count": row["word_count"],
        "is_diary_day": bool(row["is_diary_day"]),
        "is_underscore": bool(row["is_underscore"]),
    }
    if full:
        d.update(
            {
                "aliases": json.loads(row["aliases"]),
                "properties": json.loads(row["properties"]),
                "summary": row["summary"],
                "year": row["year"],
                "mtime": row["mtime"],
                "size": row["size"],
                "front_matter_error": row["front_matter_error"],
            }
        )
    return d


def _ordinary(alias: str = "n") -> str:
    """Not an underscore file and not a template: what listings show by default."""
    marks = ",".join("?" * len(EXCLUDED_FOLDERS))
    return f"{alias}.is_underscore = 0 AND {alias}.folder NOT IN ({marks})"


# ---------------------------------------------------------------------------
# Single notes
# ---------------------------------------------------------------------------


def get_note(conn: sqlite3.Connection, scope: AccessScope, path: str) -> sqlite3.Row | None:
    where, params = scope.sql("n")
    for candidate in (path, path + ".md") if not path.endswith(".md") else (path,):
        # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
        row = conn.execute(
            f"SELECT {NOTE_COLUMNS} FROM notes n WHERE n.path = ? AND {where}",
            [candidate, *params],
        ).fetchone()
        if row:
            return row
    return None


def note_exists(conn: sqlite3.Connection, path: str) -> bool:
    return conn.execute("SELECT 1 FROM notes WHERE path = ?", [path]).fetchone() is not None


def visible_link_targets(
    conn: sqlite3.Connection, scope: AccessScope, source: str
) -> dict[str, dict[str, Any]]:
    """target_raw (normalised) -> {path, title, type} for links the caller may follow."""
    where, params = scope.sql("n")
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    rows = conn.execute(
        f"""SELECT l.target_raw, l.target, n.title, n.type, n.date
            FROM links l JOIN notes n ON n.path = l.target
            WHERE l.source = ? AND {where}""",
        [source, *params],
    ).fetchall()
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        out[_norm(r["target_raw"])] = {
            "path": r["target"],
            "title": r["title"],
            "type": r["type"],
            "date": r["date"],
        }
    return out


def _norm(value: str) -> str:
    return " ".join(value.strip().lower().split())


def outgoing_links(
    conn: sqlite3.Connection, scope: AccessScope, source: str
) -> tuple[list[dict[str, Any]], list[str]]:
    """Distinct resolved targets in scope (with kinds), and the unresolved raw targets."""
    where, params = scope.sql("n")
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    rows = conn.execute(
        f"""SELECT l.target, l.kind, l.alias, n.title, n.type, n.date, n.maps
            FROM links l JOIN notes n ON n.path = l.target
            WHERE l.source = ? AND {where}
            ORDER BY l.kind, n.title""",
        [source, *params],
    ).fetchall()
    seen: dict[str, dict[str, Any]] = {}
    for r in rows:
        entry = seen.setdefault(
            r["target"],
            {
                "path": r["target"],
                "title": r["title"],
                "type": r["type"],
                "date": r["date"],
                "maps": json.loads(r["maps"]),
                "kinds": [],
            },
        )
        if r["kind"] not in entry["kinds"]:
            entry["kinds"].append(r["kind"])
    unresolved = [
        r["target_raw"]
        for r in conn.execute(
            "SELECT DISTINCT target_raw FROM links WHERE source = ? AND target IS NULL "
            "ORDER BY target_raw",
            [source],
        )
    ]
    return list(seen.values()), unresolved


def relations_grouped(
    conn: sqlite3.Connection, scope: AccessScope, source: str
) -> list[dict[str, Any]]:
    """Relations grouped by type; targets outside scope are shown as unlinked text."""
    where, params = scope.sql("n")
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    rows = conn.execute(
        f"""SELECT l.kind, l.target_raw, l.alias, l.target,
                   CASE WHEN n.path IS NOT NULL AND {where} THEN n.path END AS visible_path,
                   n.title, n.type, n.status
            FROM links l LEFT JOIN notes n ON n.path = l.target
            WHERE l.source = ? AND l.kind LIKE 'relation:%'
            ORDER BY l.id""",
        [*params, source],
    ).fetchall()
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in rows:
        rel = r["kind"].split(":", 1)[1]
        groups.setdefault(rel, []).append(
            {
                "target_raw": r["target_raw"],
                "alias": r["alias"],
                "path": r["visible_path"],
                "title": r["title"] if r["visible_path"] else r["alias"] or r["target_raw"],
                "type": r["type"] if r["visible_path"] else None,
                "status": r["status"] if r["visible_path"] else None,
            }
        )
    return [{"relation": k, "targets": v} for k, v in groups.items()]


def observations_grouped(conn: sqlite3.Connection, path: str) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT category, text FROM observations WHERE path = ? ORDER BY position", [path]
    ).fetchall()
    groups: dict[str, list[str]] = {}
    for r in rows:
        groups.setdefault(r["category"], []).append(r["text"])
    return [{"category": k, "items": v} for k, v in groups.items()]


def backlinks(conn: sqlite3.Connection, scope: AccessScope, target: str) -> list[dict[str, Any]]:
    """Notes in scope linking to `target`, each with its context sentences."""
    where, params = scope.sql("n")
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    rows = conn.execute(
        f"""SELECT n.path, n.title, n.heading, n.type, n.date, n.is_diary_day, n.is_underscore,
                   n.maps, l.kind, l.context
            FROM links l JOIN notes n ON n.path = l.source
            WHERE l.target = ? AND l.source != ? AND {where}
            ORDER BY n.is_diary_day DESC, n.date DESC, n.title, l.line""",
        [target, target, *params],
    ).fetchall()
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        entry = out.setdefault(
            r["path"],
            {
                "path": r["path"],
                "title": r["title"],
                "heading": r["heading"],
                "type": r["type"],
                "date": r["date"],
                "is_diary_day": bool(r["is_diary_day"]),
                "is_underscore": bool(r["is_underscore"]),
                "maps": json.loads(r["maps"]),
                "kinds": [],
                "contexts": [],
            },
        )
        if r["kind"] not in entry["kinds"]:
            entry["kinds"].append(r["kind"])
        if r["context"] and r["context"] not in entry["contexts"]:
            entry["contexts"].append(r["context"])
    return list(out.values())


def diary_mentions(
    conn: sqlite3.Connection, scope: AccessScope, target: str, *, descending: bool = True
) -> list[dict[str, Any]]:
    """Bases pattern 1: diary days (in scope) linking to the note, with the mention sentences."""
    where, params = scope.sql("n")
    order = "DESC" if descending else "ASC"
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    rows = conn.execute(
        f"""SELECT n.path, n.date, n.title, n.heading, l.context
            FROM links l JOIN notes n ON n.path = l.source
            WHERE l.target = ? AND n.is_diary_day = 1 AND {where}
            ORDER BY n.date {order}, l.line""",
        [target, *params],
    ).fetchall()
    out: dict[str, dict[str, Any]] = {}
    for r in rows:
        entry = out.setdefault(
            r["path"],
            {
                "path": r["path"],
                "date": r["date"],
                "title": r["title"],
                "heading": r["heading"],
                "mentions": [],
            },
        )
        if r["context"] and r["context"] not in entry["mentions"]:
            entry["mentions"].append(r["context"])
    return list(out.values())


# ---------------------------------------------------------------------------
# Maps and map tables (Bases pattern 2)
# ---------------------------------------------------------------------------


def _column_value(note: dict[str, Any], column: str) -> Any:
    if column in ("file.name", "file", "name", "title"):
        return note["title"]
    if column == "file.path":
        return note["path"]
    if column in note and column not in ("properties",):
        return note[column]
    return note.get("properties", {}).get(column)


def map_names(conn: sqlite3.Connection) -> MapNames:
    """The map-name resolver for this index (file name, title, heading, aliases, "X Hub"/"X")."""
    return MapNames.load(conn)


def map_table(
    conn: sqlite3.Connection,
    scope: AccessScope,
    map_name: str,
    order: list[str],
    sort: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    where, params = scope.sql("n")
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    rows = conn.execute(
        f"""SELECT {NOTE_COLUMNS} FROM notes n
            WHERE EXISTS (SELECT 1 FROM note_maps m WHERE m.path = n.path AND m.key = ?
                          AND m.via = 'category') AND {where}
            ORDER BY n.title COLLATE NOCASE""",
        [map_names(conn).key(map_name), *params],
    ).fetchall()
    columns = order or ["file.name", "type", "status", "updated"]
    table_rows = []
    for r in rows:
        note = row_to_note(r, full=True)
        cells = {c: _column_value(note, c) for c in columns}
        table_rows.append(
            {
                "path": note["path"],
                "title": note["title"],
                "type": note["type"],
                "status": note["status"],
                "updated": note["updated"],
                "cells": cells,
            }
        )
    if sort:
        for s in reversed(sort):
            key = s.get("property", "file.name")
            reverse = str(s.get("direction", "ASC")).upper() == "DESC"
            table_rows.sort(
                key=lambda row, k=key: (
                    row["cells"].get(k) is None,
                    str(row["cells"].get(k) or "").lower(),
                ),
                reverse=reverse,
            )
    return {"map_name": map_name, "columns": columns, "rows": table_rows}


def list_maps(conn: sqlite3.Connection, scope: AccessScope) -> list[dict[str, Any]]:
    where, params = scope.sql("n")
    where_m, params_m = scope.sql("x")
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    rows = conn.execute(
        f"""SELECT {NOTE_COLUMNS},
                   (SELECT COUNT(*) FROM note_maps m JOIN notes x ON x.path = m.path
                    WHERE m.map = n.title AND m.via = 'category' AND {where_m}) AS member_count
            FROM notes n
            WHERE n.type = 'map' AND n.folder = 'maps' AND {where}
            ORDER BY n.title COLLATE NOCASE""",
        [*params_m, *params],
    ).fetchall()
    out = []
    for r in rows:
        d = row_to_note(r)
        d["name"] = r["title"]
        d["member_count"] = r["member_count"]
        out.append(d)
    return out


def find_map(conn: sqlite3.Connection, scope: AccessScope, name: str) -> sqlite3.Row | None:
    """The map note for any of its names ("People", "People Hub", "people map", ...)."""
    where, params = scope.sql("n")
    names = map_names(conn)
    path = names.path_for(name)
    if path is not None:
        # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
        return conn.execute(
            f"""SELECT {NOTE_COLUMNS} FROM notes n
                WHERE n.path = ? AND n.type = 'map' AND n.folder = 'maps' AND {where}""",
            [path, *params],
        ).fetchone()
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    return conn.execute(
        f"""SELECT {NOTE_COLUMNS} FROM notes n
            WHERE n.type = 'map' AND n.folder = 'maps' AND lower(n.title) = lower(?) AND {where}""",
        [name.strip(), *params],
    ).fetchone()


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

_FTS_TOKEN_RE = re.compile(r"[\w'’-]+", re.UNICODE)


def fts_query(q: str) -> str | None:
    """Turn user text into a safe FTS5 MATCH expression with prefix matching on the last term."""
    tokens = _FTS_TOKEN_RE.findall(q)
    tokens = [t.replace('"', "") for t in tokens if t.strip("-'’")]
    if not tokens:
        return None
    quoted = [f'"{t}"' for t in tokens]
    quoted[-1] += "*"
    return " ".join(quoted)


def search(
    conn: sqlite3.Connection,
    scope: AccessScope,
    q: str,
    *,
    limit: int = 20,
    types: list[str] | None = None,
    include_diary: bool = True,
) -> list[dict[str, Any]]:
    match = fts_query(q)
    if not match:
        return []
    where, params = scope.sql("n")
    extra = ""
    extra_params: list[Any] = []
    if types:
        extra += " AND n.type IN (" + ",".join("?" * len(types)) + ")"
        extra_params.extend(types)
    if not include_diary:
        extra += " AND n.is_diary_day = 0"
    exact = _norm(q)
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    rows = conn.execute(
        f"""SELECT {NOTE_COLUMNS},
                   bm25(notes_fts, 0.0, 10.0, 6.0, 1.0)
                     * CASE WHEN n.is_underscore = 1 THEN 0.2 ELSE 1.0 END
                     * CASE WHEN n.folder = 'templates' THEN 0.2 ELSE 1.0 END AS score,
                   snippet(notes_fts, 3, char(2), char(3), '…', 14) AS snippet,
                   CASE WHEN lower(n.title) = ? THEN 1 ELSE 0 END AS exact_title
            FROM notes_fts f JOIN notes n ON n.path = f.path
            WHERE notes_fts MATCH ? AND {where}{extra}
            ORDER BY exact_title DESC, score ASC
            LIMIT ?""",
        [exact, match, *params, *extra_params, limit],
    ).fetchall()
    out = []
    for r in rows:
        d = row_to_note(r)
        d["snippet"] = escape_snippet(r["snippet"])
        d["score"] = round(-r["score"], 3)
        d["aliases"] = json.loads(r["aliases"])  # the editor's [[link]] completion offers them
        out.append(d)
    return out


# ---------------------------------------------------------------------------
# Facets, explore, recent
# ---------------------------------------------------------------------------


def facets(conn: sqlite3.Connection, scope: AccessScope) -> dict[str, list[dict[str, Any]]]:
    where, params = scope.sql("n")
    base = f"FROM notes n WHERE {where} AND {_ordinary('n')}"
    p = [*params, *EXCLUDED_FOLDERS]

    def counts(sql: str, extra: list[Any] | None = None) -> list[dict[str, Any]]:
        rows = conn.execute(sql, [*(extra or []), *p]).fetchall()
        return [{"value": r[0], "count": r[1]} for r in rows if r[0] is not None]

    return {
        "type": counts(f"SELECT n.type, COUNT(*) {base} GROUP BY n.type ORDER BY 2 DESC"),
        "status": counts(f"SELECT n.status, COUNT(*) {base} GROUP BY n.status ORDER BY 2 DESC"),
        "year": counts(f"SELECT n.year, COUNT(*) {base} GROUP BY n.year ORDER BY 1 DESC"),
        "map": counts(f"""SELECT m.map, COUNT(*) FROM note_maps m JOIN notes n ON n.path = m.path
                WHERE m.via = 'category' AND {where} AND {_ordinary('n')}
                GROUP BY m.map ORDER BY 2 DESC"""),
        "tag": counts(f"""SELECT t.tag, COUNT(*) FROM note_tags t JOIN notes n ON n.path = t.path
                WHERE {where} AND {_ordinary('n')} GROUP BY t.tag ORDER BY 2 DESC"""),
    }


def explore(
    conn: sqlite3.Connection,
    scope: AccessScope,
    *,
    type_: str | None = None,
    map_: str | None = None,
    tag: str | None = None,
    status: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    include_diary: bool = False,
    sort: str = "updated",
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    where, params = scope.sql("n")
    conds = [where, _ordinary("n")]
    p: list[Any] = [*params, *EXCLUDED_FOLDERS]
    if type_:
        conds.append("n.type = ?")
        p.append(type_)
    if map_:
        conds.append(
            "EXISTS (SELECT 1 FROM note_maps m WHERE m.path = n.path AND m.key = ? "
            "AND m.via = 'category')"
        )
        p.append(map_names(conn).key(map_))
    if tag:
        conds.append(
            "EXISTS (SELECT 1 FROM note_tags t WHERE t.path = n.path AND (t.tag = ? OR "
            "substr(t.tag, 1, ?) = ?))"
        )
        p.extend([tag, len(tag) + 1, tag + "/"])
    if status:
        conds.append("n.status = ?")
        p.append(status)
    if date_from:
        conds.append("COALESCE(n.date, n.updated) >= ?")
        p.append(date_from)
    if date_to:
        conds.append("COALESCE(n.date, n.updated) <= ?")
        p.append(date_to + ("" if len(date_to) == 10 else "~"))
    if not include_diary:
        conds.append("n.is_diary_day = 0")
    order = {
        "updated": "COALESCE(n.updated, n.date) DESC, n.title COLLATE NOCASE",
        "title": "n.title COLLATE NOCASE",
        "date": "COALESCE(n.date, n.updated) DESC",
        "words": "n.word_count DESC",
    }.get(sort, "COALESCE(n.updated, n.date) DESC")
    sql_where = " AND ".join(conds)
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    total = conn.execute(f"SELECT COUNT(*) FROM notes n WHERE {sql_where}", p).fetchone()[0]
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    rows = conn.execute(
        f"SELECT {NOTE_COLUMNS} FROM notes n WHERE {sql_where} ORDER BY {order} LIMIT ? OFFSET ?",
        [*p, limit, offset],
    ).fetchall()
    return {"total": total, "items": [row_to_note(r) for r in rows]}


def co_mentions(
    conn: sqlite3.Connection, scope: AccessScope, paths: list[str], *, limit: int = 50
) -> dict[str, Any]:
    """Diary days (in scope) linking ALL of `paths`, and the other notes those days link to."""
    paths = [p for p in dict.fromkeys(paths) if p]
    if not paths:
        return {"days": [], "related": []}
    where, params = scope.sql("n")
    marks = ",".join("?" * len(paths))
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    days = conn.execute(
        f"""SELECT n.path, n.date, n.title, n.heading, n.summary_short
            FROM notes n
            WHERE n.is_diary_day = 1 AND {where}
              AND (SELECT COUNT(DISTINCT l.target) FROM links l
                   WHERE l.source = n.path AND l.target IN ({marks})) = ?
            ORDER BY n.date DESC""",
        [*params, *paths, len(paths)],
    ).fetchall()
    day_paths = [d["path"] for d in days]
    related: list[dict[str, Any]] = []
    if day_paths:
        where_t, params_t = scope.sql("t")
        dmarks = ",".join("?" * len(day_paths))
        # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
        rows = conn.execute(
            f"""SELECT t.path, t.title, t.type, t.maps, COUNT(DISTINCT l.source) AS days
                FROM links l JOIN notes t ON t.path = l.target
                WHERE l.source IN ({dmarks}) AND l.target NOT IN ({marks})
                  AND t.is_diary_day = 0 AND t.is_underscore = 0 AND {where_t}
                GROUP BY t.path ORDER BY days DESC, t.title COLLATE NOCASE LIMIT ?""",
            [*day_paths, *paths, *params_t, limit],
        ).fetchall()
        related = [
            {
                "path": r["path"],
                "title": r["title"],
                "type": r["type"],
                "maps": json.loads(r["maps"]),
                "days": r["days"],
            }
            for r in rows
        ]
    return {
        "days": [
            {
                "path": d["path"],
                "date": d["date"],
                "title": d["title"],
                "heading": d["heading"],
                "summary_short": d["summary_short"],
            }
            for d in days
        ],
        "related": related,
    }


def recent(
    conn: sqlite3.Connection, scope: AccessScope, *, limit: int = 30, include_diary: bool = False
) -> list[dict[str, Any]]:
    where, params = scope.sql("n")
    diary = "" if include_diary else " AND n.is_diary_day = 0"
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    rows = conn.execute(
        f"""SELECT {NOTE_COLUMNS} FROM notes n
            WHERE {where} AND {_ordinary('n')}{diary}
            ORDER BY COALESCE(n.updated, '') DESC, n.mtime DESC LIMIT ?""",
        [*params, *EXCLUDED_FOLDERS, limit],
    ).fetchall()
    return [row_to_note(r) for r in rows]


# ---------------------------------------------------------------------------
# Diary
# ---------------------------------------------------------------------------


def diary_years(conn: sqlite3.Connection, scope: AccessScope) -> list[int]:
    where, params = scope.sql("n")
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    rows = conn.execute(
        f"""SELECT DISTINCT substr(n.date, 1, 4) AS y FROM notes n
            WHERE n.is_diary_day = 1 AND {where} ORDER BY y DESC""",
        params,
    ).fetchall()
    return [int(r["y"]) for r in rows if r["y"] and r["y"].isdigit()]


def diary_calendar(conn: sqlite3.Connection, scope: AccessScope, year: int) -> list[dict]:
    where, params = scope.sql("n")
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    rows = conn.execute(
        f"""SELECT n.path, n.date, n.word_count, n.summary_short FROM notes n
            WHERE n.is_diary_day = 1 AND substr(n.date, 1, 4) = ? AND {where}
            ORDER BY n.date""",
        [str(year), *params],
    ).fetchall()
    return [
        {
            "date": r["date"],
            "path": r["path"],
            "word_count": r["word_count"],
            "summary_short": r["summary_short"],
        }
        for r in rows
    ]


def diary_day(conn: sqlite3.Connection, scope: AccessScope, date: str) -> sqlite3.Row | None:
    where, params = scope.sql("n")
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    return conn.execute(
        f"SELECT {NOTE_COLUMNS} FROM notes n WHERE n.is_diary_day = 1 AND n.date = ? AND {where}",
        [date, *params],
    ).fetchone()


def diary_neighbours(
    conn: sqlite3.Connection, scope: AccessScope, date: str
) -> tuple[str | None, str | None]:
    where, params = scope.sql("n")
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    prev = conn.execute(
        f"""SELECT n.date FROM notes n WHERE n.is_diary_day = 1 AND n.date < ? AND {where}
            ORDER BY n.date DESC LIMIT 1""",
        [date, *params],
    ).fetchone()
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    nxt = conn.execute(
        f"""SELECT n.date FROM notes n WHERE n.is_diary_day = 1 AND n.date > ? AND {where}
            ORDER BY n.date ASC LIMIT 1""",
        [date, *params],
    ).fetchone()
    return (prev["date"] if prev else None, nxt["date"] if nxt else None)


def diary_summaries(
    conn: sqlite3.Connection, scope: AccessScope, date: str
) -> dict[str, dict[str, Any] | None]:
    """The month and year summary notes for a date, if present and visible."""
    year, month = date[:4], date[5:7]
    where, params = scope.sql("n")
    out: dict[str, dict[str, Any] | None] = {"month": None, "year": None}
    for key, path in (
        ("month", f"{DIARY_FOLDER}/{year}/{month}/_month-summary.md"),
        ("year", f"{DIARY_FOLDER}/{year}/_year-summary.md"),
    ):
        # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
        row = conn.execute(
            f"SELECT n.path, n.title, n.heading FROM notes n WHERE n.path = ? AND {where}",
            [path, *params],
        ).fetchone()
        if row:
            out[key] = {"path": row["path"], "title": row["title"], "heading": row["heading"]}
    return out


def on_this_day(conn: sqlite3.Connection, scope: AccessScope, month_day: str) -> list[dict]:
    """Diary days in other years with the same MM-DD."""
    where, params = scope.sql("n")
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    rows = conn.execute(
        f"""SELECT n.path, n.date, n.title, n.heading, n.summary_short, n.word_count
            FROM notes n
            WHERE n.is_diary_day = 1 AND substr(n.date, 6, 5) = ? AND {where}
            ORDER BY n.date DESC""",
        [month_day, *params],
    ).fetchall()
    return [
        {
            "path": r["path"],
            "date": r["date"],
            "title": r["title"],
            "heading": r["heading"],
            "summary_short": r["summary_short"],
            "word_count": r["word_count"],
            "year": int(r["date"][:4]),
        }
        for r in rows
    ]


# ---------------------------------------------------------------------------
# Graph
# ---------------------------------------------------------------------------

GRAPH_SCOPES = ("default", "knowledge", "all")


def graph(
    conn: sqlite3.Connection,
    scope: AccessScope,
    *,
    graph_scope: str = "default",
    include_diary: bool = False,
) -> dict[str, Any]:
    def node_filter(alias: str) -> tuple[str, list[Any]]:
        where, params = scope.sql(alias)
        if graph_scope == "knowledge":
            folders = f"{alias}.folder = 'knowledge'"
        elif graph_scope == "all":
            folders = f"{alias}.folder NOT IN ('templates')"
        else:
            folders = f"{alias}.folder IN ('knowledge', 'maps')"
        sql = f"{where} AND {alias}.is_underscore = 0 AND ({folders}"
        if include_diary:
            sql += f" OR {alias}.is_diary_day = 1)"
        else:
            sql += f") AND {alias}.is_diary_day = 0"
        return sql, params

    node_where, params = node_filter("n")
    # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
    rows = conn.execute(
        f"""SELECT n.path, n.title, n.type, n.maps, n.status, n.word_count, n.summary_short,
                   n.updated, n.date
            FROM notes n WHERE {node_where}""",
        params,
    ).fetchall()
    names = map_names(conn)  # the map filter in Drift matches nodes by these names
    nodes: dict[str, dict[str, Any]] = {}
    for r in rows:
        nodes[r["path"]] = {
            "id": r["path"],
            "title": r["title"],
            "type": r["type"],
            "maps": names.resolve_all(json.loads(r["maps"])),
            "status": r["status"],
            "size_words": r["word_count"],
            "degree": 0,
            "summary_short": r["summary_short"],
            "updated": r["updated"] or r["date"],
        }
    edges: dict[tuple[str, str, str], int] = {}
    if nodes:
        # Edges between nodes in the set: both ends pass the same scoped node filter.
        target_where, target_params = node_filter("t")
        # nosemgrep: sqlalchemy-execute-raw-query -- sqlite3; fragments are constants, values bound
        link_rows = conn.execute(
            f"""SELECT l.source, l.target, l.kind FROM links l
                JOIN notes n ON n.path = l.source
                JOIN notes t ON t.path = l.target
                WHERE l.target IS NOT NULL AND l.source != l.target
                  AND ({node_where}) AND ({target_where})""",
            [*params, *target_params],
        ).fetchall()
        for r in link_rows:
            key = (r["source"], r["target"], r["kind"])
            edges[key] = edges.get(key, 0) + 1
        for source, target, _kind in edges:
            nodes[source]["degree"] += 1
            nodes[target]["degree"] += 1
    return {
        "scope": graph_scope,
        "include_diary": include_diary,
        "nodes": list(nodes.values()),
        "edges": [
            {"source": s, "target": t, "kind": k, "weight": w}
            for (s, t, k), w in sorted(edges.items())
        ],
    }
