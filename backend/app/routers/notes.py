"""Notes, search, facets, explore, maps, diary, recent: all scoped by the caller's access."""

from __future__ import annotations

import json
import re

from fastapi import APIRouter, Depends, HTTPException, Query, status

from app.core.access import Principal
from app.dependencies import get_principal, requires
from app.index.db import reader
from app.services import queries
from app.services.editor import can_write
from app.services.notes import note_payload

router = APIRouter()

_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_MONTH_DAY_RE = re.compile(r"^(?:\d{4}-)?(\d{2}-\d{2})$")


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Note not found")


# --- notes -----------------------------------------------------------------


@router.get("/notes/{path:path}/backlinks")
def note_backlinks(path: str, principal: Principal = Depends(requires("backlinks"))):
    with reader() as conn:
        row = queries.get_note(conn, principal.scope, path)
        if row is None:
            raise _not_found()
        return {
            "path": row["path"],
            "backlinks": queries.backlinks(conn, principal.scope, row["path"]),
        }


@router.get("/notes/{path:path}")
def get_note(path: str, principal: Principal = Depends(get_principal)):
    """Rendered body, front matter, relations, observations, resolved Bases views, links.

    An `ambient` API key gets the summary fields only.
    """
    with reader() as conn:
        row = queries.get_note(conn, principal.scope, path)
        if row is None:
            raise _not_found()
        summary_only = not principal.can("note:full")
        payload = note_payload(conn, principal.scope, row, summary_only=summary_only)
    if not summary_only:
        payload["can_edit"] = can_write(principal, row["path"], json.loads(row["maps"]))
    return payload


# --- search / facets / explore ----------------------------------------------


@router.get("/search")
def search(
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    type: list[str] | None = Query(default=None),  # noqa: A002
    include_diary: bool = True,
    principal: Principal = Depends(requires("search")),
):
    if not q.strip():
        return {"q": q, "results": []}
    with reader() as conn:
        results = queries.search(
            conn, principal.scope, q, limit=limit, types=type, include_diary=include_diary
        )
    return {"q": q, "results": results}


@router.get("/facets")
def facets(principal: Principal = Depends(requires("facets"))):
    with reader() as conn:
        return queries.facets(conn, principal.scope)


@router.get("/explore")
def explore(
    type: str | None = None,  # noqa: A002
    map: str | None = None,  # noqa: A002
    tag: str | None = None,
    status_: str | None = Query(default=None, alias="status"),
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    include_diary: bool = False,
    sort: str = "updated",
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    principal: Principal = Depends(requires("explore")),
):
    with reader() as conn:
        return queries.explore(
            conn,
            principal.scope,
            type_=type,
            map_=map,
            tag=tag,
            status=status_,
            date_from=date_from,
            date_to=date_to,
            include_diary=include_diary,
            sort=sort,
            limit=limit,
            offset=offset,
        )


@router.get("/explore/co-mentions")
def co_mentions(
    ids: list[str] = Query(default=[]),
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(requires("explore")),
):
    """Diary days linking ALL of `ids` and the other notes those days link, with counts."""
    with reader() as conn:
        # Only ids the caller may see take part; the rest are ignored silently.
        visible = []
        for path in ids:
            row = queries.get_note(conn, principal.scope, path)
            if row is not None:
                visible.append(row["path"])
        result = queries.co_mentions(conn, principal.scope, visible, limit=limit)
        result["ids"] = visible
        return result


# --- maps ------------------------------------------------------------------


@router.get("/maps")
def list_maps(principal: Principal = Depends(requires("maps:list"))):
    with reader() as conn:
        return {"maps": queries.list_maps(conn, principal.scope)}


@router.get("/maps/{name}")
def get_map(name: str, principal: Principal = Depends(requires("maps:read"))):
    """The map note (curated content as written) plus its automatic member table."""
    with reader() as conn:
        row = queries.find_map(conn, principal.scope, name)
        if row is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Map not found")
        payload = note_payload(conn, principal.scope, row)
        table = next((b for b in payload["bases"] if b["kind"] == "map_table"), None)
        if table is None:
            table = queries.map_table(conn, principal.scope, row["title"], [])
        payload["table"] = table
        return payload


# --- diary -----------------------------------------------------------------


@router.get("/diary/calendar")
def diary_calendar(year: int | None = None, principal: Principal = Depends(requires("diary"))):
    with reader() as conn:
        years = queries.diary_years(conn, principal.scope)
        if year is None:
            year = years[0] if years else None
        days = queries.diary_calendar(conn, principal.scope, year) if year else []
    return {"year": year, "years": years, "days": days}


@router.get("/diary/on-this-day")
def diary_on_this_day(
    date: str = Query(..., description="YYYY-MM-DD or MM-DD"),
    principal: Principal = Depends(requires("diary")),
):
    m = _MONTH_DAY_RE.match(date)
    if not m:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "date must be YYYY-MM-DD or MM-DD"
        )
    with reader() as conn:
        days = queries.on_this_day(conn, principal.scope, m.group(1))
    if _DATE_RE.match(date):
        days = [d for d in days if d["date"] != date]
    return {"date": date, "days": days}


@router.get("/diary/{date}")
def diary_day(date: str, principal: Principal = Depends(requires("diary"))):
    if not _DATE_RE.match(date):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "date must be YYYY-MM-DD")
    with reader() as conn:
        row = queries.diary_day(conn, principal.scope, date)
        if row is None:
            raise _not_found()
        payload = note_payload(conn, principal.scope, row)
        prev_date, next_date = queries.diary_neighbours(conn, principal.scope, date)
        payload["prev"] = prev_date
        payload["next"] = next_date
        payload["summaries"] = queries.diary_summaries(conn, principal.scope, date)
        payload["linked"] = [
            o
            for o in payload["outgoing"]
            if o["type"] != "diary" and not o["path"].startswith("03-diary/")
        ]
        payload["can_edit"] = can_write(principal, row["path"], json.loads(row["maps"]))
        return payload


# --- recent ----------------------------------------------------------------


@router.get("/recent")
def recent(
    limit: int = Query(default=30, ge=1, le=200),
    include_diary: bool = False,
    principal: Principal = Depends(requires("recent")),
):
    with reader() as conn:
        return {
            "items": queries.recent(conn, principal.scope, limit=limit, include_diary=include_diary)
        }
