"""The editor API: raw text, save, create, append. Every write goes through basic-memory.

Who may write: the owner, and editors on notes their grants cover (`services.editor.can_write`).
Viewers and API keys get 403. Optimistic concurrency: the client sends the sha256 of the text it
loaded (`base_hash`); if the file changed since, the answer is 409 with the current text so the
UI can show a merge view. basic-memory's refusals are mapped to HTTP statuses below.
"""

from __future__ import annotations

import json
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.concurrency import run_in_threadpool

from app.config import settings
from app.core.access import Principal, normalise_folder
from app.dependencies import get_session_user
from app.index.db import reader
from app.schemas import NoteAppendIn, NoteCreateIn, NoteSaveIn
from app.services import basic_memory, queries
from app.services.editor import (
    READ_ONLY_FOLDERS,
    EditorError,
    RawNote,
    appended_section_body,
    can_write,
    check_base_hash,
    compose,
    fill_template,
    find_section,
    folder_of,
    list_templates,
    normalise_path,
    read_raw,
    require_write,
    template_for,
    wait_for_file,
)
from app.vault.parser import parse_note

logger = logging.getLogger("knowledge.editor")

router = APIRouter()

# basic-memory refusal code -> HTTP status. Anything unknown is a 502 (the write may have landed).
_BM_STATUS: dict[str, int] = {
    basic_memory.NOT_FOUND: status.HTTP_404_NOT_FOUND,
    basic_memory.ALREADY_EXISTS: status.HTTP_409_CONFLICT,
    basic_memory.REVISION_CONFLICT: status.HTTP_409_CONFLICT,
    basic_memory.INVALID_ARGUMENTS: status.HTTP_422_UNPROCESSABLE_CONTENT,
    basic_memory.UNSUPPORTED: status.HTTP_422_UNPROCESSABLE_CONTENT,
    "OUTSIDE_PROJECT": status.HTTP_422_UNPROCESSABLE_CONTENT,
    basic_memory.LOCKED: status.HTTP_423_LOCKED,
    basic_memory.UNAVAILABLE: status.HTTP_503_SERVICE_UNAVAILABLE,
    basic_memory.NOT_CONFIGURED: status.HTTP_503_SERVICE_UNAVAILABLE,
    basic_memory.OUTCOME_UNKNOWN: status.HTTP_502_BAD_GATEWAY,
}


def _http(exc: EditorError) -> HTTPException:
    return HTTPException(exc.status, {"code": exc.code, "message": exc.message, **exc.extra})


def _bm_http(exc: basic_memory.BasicMemoryError) -> HTTPException:
    detail: dict[str, Any] = {
        "code": exc.code.lower(),
        "message": exc.message,
        "source": "basic-memory",
    }
    if exc.try_instead:
        detail["try_instead"] = exc.try_instead
    return HTTPException(_BM_STATUS.get(exc.code, status.HTTP_502_BAD_GATEWAY), detail)


def _visible_row(principal: Principal, path: str):
    with reader() as conn:
        return queries.get_note(conn, principal.scope, path)


def _require_editor_enabled() -> None:
    if not settings.editor_enabled:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            {
                "code": "not_configured",
                "message": "Editing is off: KNOWLEDGE_BASIC_MEMORY_URL is not set.",
            },
        )


async def _land_and_reindex(
    request: Request, path: str, previous_hash: str | None
) -> tuple[RawNote | None, bool]:
    landed, settled = await wait_for_file(path, previous_hash=previous_hash)
    if not settled:
        logger.warning("Saved %s but the vault copy did not change within the settle time", path)
    watcher = getattr(request.app.state, "watcher", None)
    if watcher is not None:
        await run_in_threadpool(watcher.rebuild)
    return landed, settled


def _saved(
    path: str,
    landed: RawNote | None,
    settled: bool,
    change: basic_memory.NoteChange,
    *,
    created: bool = False,
) -> dict[str, Any]:
    out: dict[str, Any] = {
        "path": path,
        "settled": settled,
        "created": created,
        "basic_memory": {
            "action": change.action,
            "file_path": change.file_path,
            "permalink": change.permalink,
            "checksum": change.checksum,
        },
    }
    if landed is not None:
        out.update(landed.as_dict())
    else:
        out.update({"hash": None, "text": None, "front_matter": None, "body": None})
    return out


# --- config -------------------------------------------------------------------


@router.get("/editor/config")
def editor_config(principal: Principal = Depends(get_session_user)):
    """What the editor UI needs: is editing on, what may this user create, templates, types."""
    role = principal.user.role
    can_edit = role in ("owner", "editor")
    with reader() as conn:
        where, params = principal.scope.sql("n")
        rows = conn.execute(
            f"SELECT DISTINCT n.folder FROM notes n WHERE {where} AND n.folder != '' "
            "ORDER BY n.folder",
            params,
        ).fetchall()
        facets = queries.facets(conn, principal.scope)
    folders = [r["folder"] for r in rows if r["folder"] not in READ_ONLY_FOLDERS]
    if role == "editor":
        granted = [normalise_folder(g.value) for g in principal.user.grants if g.kind == "folder"]
        folders = sorted({*granted})
    elif role != "owner":
        folders = []
    templates = list_templates() if can_edit else []
    types = {t["value"] for t in facets["type"]} - {"diary", "summary", "map", "template"}
    for t in templates:
        types.update(t.types)
    return {
        "enabled": settings.editor_enabled,
        "can_edit": can_edit,
        "role": role,
        "folders": folders,
        "maps": (
            sorted(g.value for g in principal.user.grants if g.kind == "map")
            if role == "editor"
            else [m["value"] for m in facets["map"]]
        ),
        "templates": [t.as_dict() for t in templates],
        "types": sorted(types),
    }


# --- raw text -----------------------------------------------------------------


@router.get("/notes/{path:path}/raw")
def note_raw(path: str, principal: Principal = Depends(get_session_user)):
    """The file as it is: text, hash, front matter and body, plus whether the caller may edit."""
    row = _visible_row(principal, path)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Note not found")
    current = read_raw(row["path"])
    if current is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Note not found")
    out = current.as_dict()
    out["can_edit"] = can_write(principal, row["path"], json.loads(row["maps"]))
    out["editor_enabled"] = settings.editor_enabled
    return out


# --- save ---------------------------------------------------------------------


@router.put("/notes/{path:path}")
async def save_note(
    path: str,
    payload: NoteSaveIn,
    request: Request,
    principal: Principal = Depends(get_session_user),
):
    """Replace a note's front matter and/or body (or the whole text) through bm_write."""
    row = _visible_row(principal, path)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Note not found")
    path = row["path"]
    try:
        require_write(principal, path, json.loads(row["maps"]))
        _require_editor_enabled()
        current = read_raw(path)
        if current is None:
            raise EditorError(404, "not_found", "Note not found")
        check_base_hash(current, payload.base_hash)
        if payload.text is not None:
            text = payload.text.replace("\r\n", "\n")
        else:
            fm = payload.front_matter if payload.front_matter is not None else current.front_matter
            body = payload.body if payload.body is not None else current.body
            text = compose(fm, body, current)
        # An editor may not move a note out of their own scope with its new categories.
        parsed = parse_note(path, text)
        if not can_write(principal, path, parsed.maps):
            raise EditorError(
                403, "forbidden", "The new maps would put this note outside your grants"
            )
        if text == current.text:
            return {**current.as_dict(), "settled": True, "created": False, "unchanged": True}
        change = await basic_memory.client().write_note(path, text, overwrite=True)
    except EditorError as exc:
        raise _http(exc) from exc
    except basic_memory.BasicMemoryError as exc:
        raise _bm_http(exc) from exc
    landed, settled = await _land_and_reindex(request, path, current.hash)
    return _saved(path, landed, settled, change)


# --- create -------------------------------------------------------------------


@router.post("/notes", status_code=status.HTTP_201_CREATED)
async def create_note(
    payload: NoteCreateIn,
    request: Request,
    principal: Principal = Depends(get_session_user),
):
    """Create a note in a folder from the template that fits (templates/<folder>.md or the type's)."""
    try:
        folder = normalise_folder(payload.folder)
        title = " ".join(payload.title.split())
        if not folder:
            raise EditorError(422, "invalid_path", "A folder is required")
        if not title or "/" in title or "\\" in title or title.startswith("."):
            raise EditorError(422, "invalid_title", "The title cannot contain slashes")
        path = normalise_path(f"{folder}/{title}")
        maps = [m.strip() for m in payload.maps if m.strip()]
        if folder_of(path) in READ_ONLY_FOLDERS:
            raise EditorError(403, "forbidden", "Templates are not edited here")
        require_write(principal, path, maps)
        _require_editor_enabled()
        if read_raw(path) is not None:
            raise EditorError(409, "already_exists", f"A note already exists at {path}", path=path)
        note_type = payload.type.strip().lower() if payload.type else None
        template = template_for(folder, note_type)
        fm, body = fill_template(
            template,
            title=title,
            note_type=note_type,
            maps=maps,
            extra=payload.front_matter,
            body=payload.body,
        )
        text = compose(fm, body)
        change = await basic_memory.client().write_note(path, text, overwrite=False)
    except EditorError as exc:
        raise _http(exc) from exc
    except basic_memory.BasicMemoryError as exc:
        raise _bm_http(exc) from exc
    written = change.file_path or path
    landed, settled = await _land_and_reindex(request, written, None)
    out = _saved(written, landed, settled, change, created=True)
    out["template"] = template.path if template else None
    return out


# --- append -------------------------------------------------------------------


@router.post("/notes/{path:path}/append")
async def append_to_note(
    path: str,
    payload: NoteAppendIn,
    request: Request,
    principal: Principal = Depends(get_session_user),
):
    """Append text to the end of a note, or to the end of one of its sections (bm_edit)."""
    row = _visible_row(principal, path)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Note not found")
    path = row["path"]
    try:
        require_write(principal, path, json.loads(row["maps"]))
        _require_editor_enabled()
        current = read_raw(path)
        if current is None:
            raise EditorError(404, "not_found", "Note not found")
        check_base_hash(current, payload.base_hash)
        bm = basic_memory.client()
        if payload.section:
            section = find_section(current.body, payload.section)
            if section is None or section.heading is None:
                raise EditorError(
                    422, "no_such_section", f"No section '{payload.section}' in {path}"
                )
            change = await bm.edit_note(
                path,
                "replace_section",
                content=appended_section_body(section, payload.content),
                section=section.heading,
                replace_subsections=False,
            )
        else:
            change = await bm.edit_note(path, "append", content=payload.content.rstrip("\n"))
    except EditorError as exc:
        raise _http(exc) from exc
    except basic_memory.BasicMemoryError as exc:
        raise _bm_http(exc) from exc
    landed, settled = await _land_and_reindex(request, path, current.hash)
    return _saved(path, landed, settled, change)
