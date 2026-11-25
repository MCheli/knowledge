"""The Raw area: the owner's read-only window onto KNOWLEDGE_RAW_DIR (and KNOWLEDGE_RAW_WORK_DIR,
shown as its work-laptop folder).

Owner only, signed in with a session. Everyone else (editors, viewers, people waiting on an
access request, anonymous callers and every API key, the ambient key included) gets 404, as
does everyone when the raw folder is not configured, so the area does not show it exists.
There are no write endpoints. See app.services.raw for the path rules.
"""

from __future__ import annotations

from urllib.parse import quote

from fastapi import APIRouter, Cookie, Depends, Header, HTTPException, Response, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.config import settings
from app.core.access import Principal
from app.db.base import get_db
from app.dependencies import API_KEY_HEADER, SESSION_COOKIE, get_principal
from app.services import raw

router = APIRouter()


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Not found")


def raw_root(
    response: Response,
    session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    x_api_key: str | None = Header(default=None, alias=API_KEY_HEADER),
    db: Session = Depends(get_db),
) -> raw.Roots:
    """The raw roots for the owner's session; 404 for anyone else or when it is not configured.

    The work laptop's folder, when mounted, joins the main root as its "work-laptop" folder.
    """
    root = settings.raw_dir
    if root is None:
        raise _not_found()
    try:
        principal: Principal = get_principal(response, session, x_api_key, db)
    except HTTPException as exc:
        raise _not_found() from exc
    if not principal.is_owner:
        raise _not_found()
    work = settings.raw_work_dir
    return raw.Roots(main=root, mounts={raw.WORK_FOLDER: work} if work is not None else {})


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except raw.RawError as exc:
        raise _not_found() from exc


@router.get("/raw/list")
def raw_list(path: str = "", roots: raw.Roots = Depends(raw_root)):
    """A folder's entries (folders first), its breadcrumbs, and whether transcripts exist.

    A path naming a file answers with that file instead (kind "file", the /raw/file shape), so a
    /raw?path= link opens files and folders alike.
    """
    return _call(raw.list_dir, roots, path)


@router.get("/raw/file")
def raw_file(path: str = "", roots: raw.Roots = Depends(raw_root)):
    """One file's details; text files under 5 MB come with their content."""
    return _call(raw.read_file, roots, path)


@router.get("/raw/download")
def raw_download(path: str = "", roots: raw.Roots = Depends(raw_root)):
    """The file as an attachment, as plain text or an opaque byte stream, never rendered."""
    target, name, is_text = _call(raw.file_for_download, roots, path)
    media_type = "text/plain; charset=utf-8" if is_text else "application/octet-stream"
    ascii_name = name.encode("ascii", "replace").decode().replace('"', "_").replace("?", "_")
    return FileResponse(
        target,
        media_type=media_type,
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(name)}"
            ),
            "X-Content-Type-Options": "nosniff",
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/raw/transcripts/calendar")
def raw_transcript_calendar(roots: raw.Roots = Depends(raw_root)):
    """Every day with a house transcript, with its file size (the date browser's shading)."""
    return raw.transcript_calendar(roots)


@router.get("/raw/transcripts/{date}")
def raw_transcript_day(date: str, roots: raw.Roots = Depends(raw_root)):
    """One day's transcript as time-ordered lines with their rooms."""
    if not raw.is_iso_date(date):
        raise _not_found()
    return _call(raw.transcript_day, roots, date)


@router.get("/raw/search")
def raw_search(
    q: str = "",
    path: str = "",
    roots: raw.Roots = Depends(raw_root),
):
    """Grep the raw files on demand (case-insensitive), bounded by time and result count.

    Parameters are checked after the owner check, so a stranger sees 404, never a 422.
    """
    q = q.strip()
    if not 2 <= len(q) <= 200:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Search for 2 to 200 characters")
    return _call(
        raw.search,
        roots,
        q,
        within=path,
        max_results=settings.RAW_SEARCH_MAX_RESULTS,
        max_seconds=settings.RAW_SEARCH_SECONDS,
    )
