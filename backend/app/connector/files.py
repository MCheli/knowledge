"""The raw_* and template_* tools: read-only files the notes index doesn't hold.

They replace homelab-mcp's Seafile tools (find_files, read_file, search_text, list_directory)
for what routines like the daily diary read there: the raw dumps (the Seafile library's 05-raw,
which is this server's raw folder plus the work laptop's dumps under work-laptop/) and the note
templates (basic-memory doesn't index templates/, so notes_read can't see them).

Same scope as the Seafile tools gave, nothing broader: the raw area is KNOWLEDGE_RAW_DIR with
KNOWLEDGE_RAW_WORK_DIR as its work-laptop folder, through app.services.raw's path rules (no
absolute paths, `..`, hidden segments or symlink escapes); templates are the vault's templates/
folder only. Reads are capped at MAX_READ_BYTES and come back in pages; the grep is bounded by
file count, file size, matches and time. Nothing here writes, and nothing logs paths or text
(each call logs only its tool name and caller, app.connector.caller).
"""

from __future__ import annotations

import fnmatch
import os
import time
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any
from zoneinfo import ZoneInfo

import anyio.to_thread
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from app.config import settings
from app.connector.caller import log_call
from app.connector.notes import READ_ONLY
from app.services import raw

MAX_READ_BYTES = 2 * 1024 * 1024
SEARCH_MAX_FILES = 400
SEARCH_MAX_FILE_BYTES = 512 * 1024
SEARCH_SECONDS = 20.0
# Dates without an offset ("2026-11-10") are read in Mark's time zone.
LOCAL_TZ = ZoneInfo("America/New_York")
TEXT_SUFFIXES = (
    ".md",
    ".txt",
    ".json",
    ".jsonl",
    ".yaml",
    ".yml",
    ".csv",
    ".tsv",
    ".log",
    ".html",
    ".xml",
    ".toml",
    ".ini",
)
# Seafile paths were "/05-raw/<...>"; the same path works here, as does "<...>" alone.
RAW_PREFIX = "05-raw"
TEMPLATES_FOLDER = "templates"

FILES_INSTRUCTIONS = """\
 The raw_* tools read the raw nightly dumps (what Seafile's 05-raw held: house-transcripts, \
iphone-health, mac-mini, one-off, whole-foods, work-laptop and README.md), read-only: \
raw_list for one folder, raw_find to find files by name or date (newest first), raw_read to \
read one in pages, raw_search to grep. Paths are relative to the raw folder \
("house-transcripts/2026/2026-11-20.md"); a leading "05-raw/" is accepted. template_list and \
template_read read the note templates under templates/, which notes_read can't see.\
"""


# --- paths --------------------------------------------------------------------------


def raw_roots() -> raw.Roots:
    root = settings.raw_dir
    if root is None:
        raise ToolError("The raw folder isn't configured on this server.")
    work = settings.raw_work_dir
    return raw.Roots(main=root, mounts={raw.WORK_FOLDER: work} if work is not None else {})


def raw_rel(path: str | None) -> str:
    """A raw-area path from a caller: strips a leading "/" and "05-raw/", keeps the rest as is."""
    text = (path or "").strip()
    while text.startswith("/"):
        text = text[1:]
    if text == RAW_PREFIX or text.startswith(RAW_PREFIX + "/"):
        text = text[len(RAW_PREFIX) :].lstrip("/")
    return text.rstrip("/")


def locate(roots: raw.Roots, path: str | None) -> raw.Located:
    try:
        return raw.resolve(roots, raw_rel(path))
    except raw.RawError as e:
        raise ToolError("Not found.") from e


def templates_root() -> Path:
    root = (settings.vault_path / TEMPLATES_FOLDER).resolve()
    if not root.is_dir():
        raise ToolError("The templates folder isn't there.")
    return root


def template_path(name: str) -> Path:
    """A file under templates/: "Daily note template.md", "templates/Daily note template.md"
    or the name without ".md"."""
    text = (name or "").strip().lstrip("/")
    if text == TEMPLATES_FOLDER or text.startswith(TEMPLATES_FOLDER + "/"):
        text = text[len(TEMPLATES_FOLDER) :].lstrip("/")
    try:
        rel = raw.check_relative(text)
    except raw.RawError as e:
        raise ToolError("Not found.") from e
    if not rel.parts:
        raise ToolError('Give a template name, e.g. "Daily note template.md".')
    root = templates_root()
    for candidate in (rel, rel.with_name(rel.name + ".md")):
        try:
            target = (root / candidate).resolve(strict=True)
        except (OSError, RuntimeError, ValueError):
            continue
        if target.is_relative_to(root) and target.is_file():
            return target
    raise ToolError("Not found.")


# --- helpers ------------------------------------------------------------------------


def decode_text(data: bytes) -> str | None:
    if b"\x00" in data[:8192]:
        return None
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as e:
        # A multi-byte character cut at a truncation boundary is still text.
        if e.start >= len(data) - 4:
            return data[: e.start].decode("utf-8")
        return None


def parse_since(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(value)
    except ValueError as e:
        raise ToolError("modified_since must be an ISO date like 2026-11-01") from e
    return dt if dt.tzinfo else dt.replace(tzinfo=LOCAL_TZ)


def _modified(stat: os.stat_result) -> str:
    return datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat()


def read_page(path: Path, shown: str, offset: int, max_chars: int) -> dict[str, Any]:
    max_chars = max(1000, min(max_chars, 200_000))
    offset = max(0, offset)
    with path.open("rb") as fh:
        data = fh.read(MAX_READ_BYTES + 1)
    truncated = len(data) > MAX_READ_BYTES
    data = data[:MAX_READ_BYTES]
    text = decode_text(data)
    if text is None:
        return {
            "path": shown,
            "binary": True,
            "size_read": len(data),
            "note": "Binary file; only text files can be read.",
        }
    page = text[offset : offset + max_chars]
    end = offset + len(page)
    more = end < len(text)
    return {
        "path": shown,
        "offset": offset,
        "content": page,
        "next_offset": end if more else None,
        "file_truncated_at_bytes": MAX_READ_BYTES if truncated else None,
    }


def walk_files(roots: raw.Roots, base: raw.Located) -> list[tuple[Path, str, os.stat_result]]:
    """(file, raw-area path, stat) for every regular file under base; symlinks are skipped,
    hidden folders and replaced folders pruned (app.services.raw._search_walk)."""
    out = []
    for dirpath, _dirnames, filenames, root, prefix in raw._search_walk(roots, base):
        for name in filenames:
            if name.startswith("."):
                continue
            path = Path(dirpath) / name
            if path.is_symlink():
                continue
            try:
                stat = path.stat()
            except OSError:
                continue
            rel = raw._join(prefix, PurePosixPath(path.relative_to(root).as_posix()))
            out.append((path, rel, stat))
    return out


# --- the tools' bodies (sync; run in a worker thread) --------------------------------


def _raw_list(path: str) -> dict[str, Any]:
    roots = raw_roots()
    rel = raw_rel(path)
    try:
        listing = raw.list_dir(roots, rel)
    except raw.RawError as e:
        raise ToolError("Not found.") from e
    if listing["kind"] == "file":
        raise ToolError("That's a file; read it with raw_read.")
    entries = []
    for e in listing["entries"]:
        d = {"path": e["path"], "name": e["name"], "type": e["kind"], "modified": e["modified"]}
        if e["kind"] == "file":
            d["size"] = e["size"]
        entries.append(d)
    return {"path": listing["path"], "entries": entries}


def _raw_find(
    path: str, name_glob: str | None, modified_since: str | None, limit: int
) -> dict[str, Any]:
    since = parse_since(modified_since)
    limit = max(1, min(limit, 1000))
    roots = raw_roots()
    base = locate(roots, path)
    if not base.path.is_dir():
        raise ToolError("Not a folder.")
    files = []
    for _path, rel, stat in walk_files(roots, base):
        name = rel.rsplit("/", 1)[-1]
        if name_glob and not fnmatch.fnmatch(name.lower(), name_glob.lower()):
            continue
        if since and datetime.fromtimestamp(stat.st_mtime, tz=UTC) < since:
            continue
        files.append((stat.st_mtime, rel, name, stat))
    files.sort(key=lambda f: f[0], reverse=True)
    return {
        "count": len(files),
        "truncated": len(files) > limit,
        "files": [
            {
                "path": rel,
                "name": name,
                "type": "file",
                "modified": _modified(stat),
                "size": stat.st_size,
            }
            for _m, rel, name, stat in files[:limit]
        ],
    }


def _raw_read(path: str, offset: int, max_chars: int) -> dict[str, Any]:
    roots = raw_roots()
    where = locate(roots, path)
    if not where.path.is_file():
        raise ToolError("That's a folder, not a file; list it with raw_list.")
    return read_page(where.path, where.rel, offset, max_chars)


def _raw_search(query: str, path: str, case_sensitive: bool, max_matches: int) -> dict[str, Any]:
    if not query.strip():
        raise ToolError("query is empty")
    max_matches = max(1, min(max_matches, 500))
    needle = query if case_sensitive else query.lower()
    roots = raw_roots()
    base = locate(roots, path)
    if not base.path.is_dir():
        raise ToolError("Not a folder.")
    candidates = [f for f in walk_files(roots, base) if f[1].lower().endswith(TEXT_SUFFIXES)]
    candidates.sort(key=lambda f: f[2].st_mtime, reverse=True)
    skipped_large = [f for f in candidates if f[2].st_size > SEARCH_MAX_FILE_BYTES]
    candidates = [f for f in candidates if f[2].st_size <= SEARCH_MAX_FILE_BYTES]
    skipped_over_limit = max(0, len(candidates) - SEARCH_MAX_FILES)
    deadline = time.monotonic() + SEARCH_SECONDS
    matches: list[dict] = []
    searched = 0
    timed_out = False
    for file, rel, _stat in candidates[:SEARCH_MAX_FILES]:
        if time.monotonic() > deadline:
            timed_out = True
            break
        try:
            data = file.read_bytes()[:SEARCH_MAX_FILE_BYTES]
        except OSError:
            continue
        searched += 1
        text = decode_text(data)
        if text is None:
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if needle in (line if case_sensitive else line.lower()):
                matches.append({"path": rel, "line": n, "text": line[:500]})
                if len(matches) >= max_matches:
                    break
        if len(matches) >= max_matches:
            break
    return {
        "query": query,
        "files_searched": searched,
        "files_skipped_too_large": len(skipped_large),
        "files_skipped_over_limit": skipped_over_limit,
        "match_limit_reached": len(matches) >= max_matches,
        "timed_out": timed_out,
        "matches": matches,
    }


def _template_list() -> dict[str, Any]:
    root = templates_root()
    files = []
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if not d.startswith("."))
        for name in sorted(filenames):
            path = Path(dirpath) / name
            if name.startswith(".") or path.is_symlink():
                continue
            stat = path.stat()
            rel = f"{TEMPLATES_FOLDER}/{path.relative_to(root).as_posix()}"
            files.append(
                {"path": rel, "name": name, "modified": _modified(stat), "size": stat.st_size}
            )
    return {"count": len(files), "files": files}


def _template_read(name: str, offset: int, max_chars: int) -> dict[str, Any]:
    target = template_path(name)
    shown = f"{TEMPLATES_FOLDER}/{target.relative_to(templates_root()).as_posix()}"
    return read_page(target, shown, offset, max_chars)


# --- registration -------------------------------------------------------------------


def register_file_tools(mcp: MCPServer) -> list[str]:
    """Add the raw_* and template_* tools (all read-only). Returns their names."""

    async def raw_list(path: str = "") -> dict:
        """List one folder of the raw dumps (not recursive). "" is the top of the raw folder.

        Paths are relative to the raw folder, e.g. "house-transcripts/2026"; a leading
        "05-raw/" (the Seafile path) is accepted.
        """
        log_call("raw_list")
        return await anyio.to_thread.run_sync(_raw_list, path)

    async def raw_find(
        path: str = "",
        name_glob: str | None = None,
        modified_since: str | None = None,
        limit: int = 200,
    ) -> dict:
        """Find files under a folder of the raw dumps, newest first.

        name_glob matches the file name, case-insensitively (e.g. "2026-11-*.md").
        modified_since is an ISO date or datetime (US Eastern unless it has an
        offset); only files changed at or after it are returned. E.g. the latest dumps:
        raw_find("mac-mini", name_glob="manifest.json", modified_since="2026-11-01").
        """
        log_call("raw_find")
        return await anyio.to_thread.run_sync(_raw_find, path, name_glob, modified_since, limit)

    async def raw_read(path: str, offset: int = 0, max_chars: int = 60000) -> dict:
        """Read a text file from the raw dumps.

        Long files come back in pages: pass the returned next_offset as offset to
        continue. Binary files (images, PDFs) are reported, not returned.
        """
        log_call("raw_read")
        return await anyio.to_thread.run_sync(_raw_read, path, offset, max_chars)

    async def raw_search(
        query: str, path: str = "", case_sensitive: bool = False, max_matches: int = 100
    ) -> dict:
        """Search the contents of text files under a folder of the raw dumps for a phrase.

        Returns matching lines with file paths and line numbers, newest files first.
        Only text-like files (.md, .txt, .json, .yaml, .csv, ...) up to a size cap
        are searched, at most 400 files per call; skipped counts are reported. Narrow
        path (e.g. "house-transcripts/2026") to search older files.
        """
        log_call("raw_search")
        return await anyio.to_thread.run_sync(_raw_search, query, path, case_sensitive, max_matches)

    async def template_list() -> dict:
        """List the note templates (templates/), e.g. "templates/Daily note template.md"."""
        log_call("template_list")
        return await anyio.to_thread.run_sync(_template_list)

    async def template_read(name: str, offset: int = 0, max_chars: int = 60000) -> dict:
        """Read one note template: "Daily note template.md" (or "templates/Daily note
        template.md", or without ".md"). The templates are read-only; copy one into a new
        note with notes_write. Long files come back in pages via next_offset.
        """
        log_call("template_read")
        return await anyio.to_thread.run_sync(_template_read, name, offset, max_chars)

    tools = [raw_list, raw_find, raw_read, raw_search, template_list, template_read]
    for fn in tools:
        mcp.add_tool(fn, annotations=READ_ONLY)
    return [fn.__name__ for fn in tools]
