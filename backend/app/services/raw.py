"""The raw dumps folder (KNOWLEDGE_RAW_DIR): safe path resolution, listing, reading, the house
transcripts and an on-demand grep.

Everything here is read-only and never touches the index. Paths come from the client relative to
the raw area; `resolve` refuses absolute paths, `..`, hidden segments, anything that resolves
outside its root (symlinks included). Every folder is served alike, work-laptop included; the
router keeps the whole area to the owner's session.

The area can have more than one root. Besides the main one, a separately mounted folder (the
work laptop's dumps, KNOWLEDGE_RAW_WORK_DIR) shows up as one more top-level folder, because
Docker can't nest a mount inside the read-only /raw. A mounted folder takes precedence: a real
folder of the same name in the main root is hidden and never served, even through a symlink.
Each root is its own jail; nothing may resolve out of the root it was reached through.
"""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

TRANSCRIPTS_FOLDER = "house-transcripts"
WORK_FOLDER = "work-laptop"
TEXT_SUFFIXES = frozenset(
    {".md", ".markdown", ".txt", ".text", ".log", ".csv", ".tsv", ".json", ".jsonl", ".ndjson"}
    | {".yaml", ".yml", ".toml", ".ini", ".ics", ".vtt", ".srt", ".xml", ".html", ".htm"}
)
# Larger text files are listed and downloadable, but not shown inline.
MAX_VIEW_BYTES = 5 * 1024 * 1024
# The grep skips files larger than this.
MAX_SEARCH_FILE_BYTES = 10 * 1024 * 1024
_SNIFF_BYTES = 4096
_DATE_FILE = re.compile(r"^(\d{4}-\d{2}-\d{2})\.(?:md|txt)$")
# "HH:MM:SS — Room: text"; the dash may be an em/en dash or a hyphen, the seconds are optional
# and a list marker in front is tolerated.
_TRANSCRIPT_LINE = re.compile(
    r"^\s*(?:[-*]\s+)?(\d{1,2}:\d{2}(?::\d{2})?)\s*[—–-]\s*([^:\n]{1,80}?)\s*:\s?(.*)$"
)


class RawError(Exception):
    """Anything the caller should see as 404: missing, refused or outside the root."""


def _hidden(name: str) -> bool:
    return name.startswith(".")


def check_relative(rel: str | None) -> PurePosixPath:
    """Validate a client path before it touches the filesystem."""
    rel = (rel or "").strip()
    if "\x00" in rel or "\\" in rel or rel.startswith("/") or re.match(r"^[A-Za-z]:", rel):
        raise RawError(rel)
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    for part in parts:
        if part == ".." or _hidden(part):
            raise RawError(rel)
    return PurePosixPath(*parts) if parts else PurePosixPath()


@dataclass(frozen=True)
class Roots:
    """The main raw root and the folders mounted beside it (top-level name -> resolved root)."""

    main: Path
    mounts: dict[str, Path] = field(default_factory=dict)


@dataclass(frozen=True)
class Located:
    """A resolved path and the root it was reached through."""

    path: Path  # absolute, symlinks resolved
    rel: str  # the clean path the client sees ("" is the top of the area)
    root: Path
    prefix: str  # the mount's top-level name, or "" for the main root


def _join(prefix: str, real: PurePosixPath) -> str:
    rest = real.as_posix() if real.parts else ""
    return "/".join(p for p in (prefix, rest) if p)


def _allowed(roots: Roots, root: Path, prefix: str, target: Path) -> PurePosixPath | None:
    """target relative to root if it may be served, else None.

    Refused: anything outside root, anything under a hidden segment (a symlink inside the root
    may still point into a hidden folder), and anything in the main root under a folder that a
    mount replaces.
    """
    if not target.is_relative_to(root):
        return None
    real = PurePosixPath(target.relative_to(root).as_posix())
    if any(_hidden(p) for p in real.parts):
        return None
    if not prefix and real.parts and real.parts[0] in roots.mounts:
        return None
    return real


def resolve(roots: Roots, rel: str | None) -> Located:
    """Where rel points, through the mount it starts with or the main root, or RawError."""
    clean = check_relative(rel)
    parts = clean.parts
    if parts and parts[0] in roots.mounts:
        root, prefix, sub = roots.mounts[parts[0]], parts[0], PurePosixPath(*parts[1:])
    else:
        root, prefix, sub = roots.main, "", clean
    try:
        target = (root / sub).resolve(strict=True)
    except (OSError, RuntimeError, ValueError) as exc:
        raise RawError(str(clean)) from exc
    real = _allowed(roots, root, prefix, target)
    if real is None:
        raise RawError(str(clean))
    return Located(path=target, rel=_join(prefix, real), root=root, prefix=prefix)


def _safe_child(roots: Roots, where: Located, entry: os.DirEntry) -> Path | None:
    """The resolved child if it may be shown, else None (hidden, escaping or replaced)."""
    if _hidden(entry.name):
        return None
    if not where.rel and entry.name in roots.mounts:
        return None  # the mount is listed in its place
    try:
        target = Path(entry.path).resolve(strict=True)
    except (OSError, RuntimeError):
        return None
    if _allowed(roots, where.root, where.prefix, target) is None:
        return None
    return target


def looks_like_text(path: Path) -> bool:
    if path.suffix.lower() in TEXT_SUFFIXES:
        return True
    if path.suffix:
        return False
    try:
        with path.open("rb") as fh:
            head = fh.read(_SNIFF_BYTES)
    except OSError:
        return False
    if b"\x00" in head:
        return False
    try:
        head.decode("utf-8")
    except UnicodeDecodeError as exc:
        return exc.start >= len(head) - 4  # a multi-byte character cut at the sniff boundary
    return True


def _mtime(stat: os.stat_result) -> str:
    return datetime.fromtimestamp(stat.st_mtime, tz=UTC).isoformat()


def breadcrumbs(rel: str) -> list[dict[str, str]]:
    crumbs = [{"name": "Raw", "path": ""}]
    parts = [p for p in rel.split("/") if p]
    for i, part in enumerate(parts):
        crumbs.append({"name": part, "path": "/".join(parts[: i + 1])})
    return crumbs


def _entry(name: str, path: str, child: Path) -> dict[str, Any] | None:
    try:
        stat = child.stat()
    except OSError:
        return None
    is_dir = child.is_dir()
    return {
        "name": name,
        "path": path,
        "kind": "dir" if is_dir else "file",
        "size": None if is_dir else stat.st_size,
        "modified": _mtime(stat),
        "text": False if is_dir else looks_like_text(child),
    }


def list_dir(roots: Roots, rel: str | None) -> dict[str, Any]:
    """A folder's listing (kind "dir"), or, when rel names a file, that file (kind "file"), so
    one link shape (/raw?path=...) opens either."""
    where = resolve(roots, rel)
    clean = where.rel
    if where.path.is_file():
        return {"kind": "file", **_file_details(where)}
    if not where.path.is_dir():
        raise RawError(clean)
    entries: list[dict[str, Any]] = []
    with os.scandir(where.path) as it:
        for entry in it:
            child = _safe_child(roots, where, entry)
            if child is None:
                continue
            item = _entry(entry.name, f"{clean}/{entry.name}" if clean else entry.name, child)
            if item is not None:
                entries.append(item)
    if not clean:
        for name, mount in roots.mounts.items():
            item = _entry(name, name, mount)
            if item is not None:
                entries.append(item)
    entries.sort(key=lambda e: (e["kind"] != "dir", e["name"].lower()))
    return {
        "kind": "dir",
        "path": clean,
        "breadcrumbs": breadcrumbs(clean),
        "entries": entries,
        "has_transcripts": _transcripts_root(roots) is not None,
    }


def read_file(roots: Roots, rel: str | None) -> dict[str, Any]:
    where = resolve(roots, rel)
    if not where.path.is_file():
        raise RawError(where.rel)
    return _file_details(where)


def _file_details(where: Located) -> dict[str, Any]:
    target, clean = where.path, where.rel
    stat = target.stat()
    out: dict[str, Any] = {
        "path": clean,
        "name": target.name,
        "breadcrumbs": breadcrumbs(clean),
        "size": stat.st_size,
        "modified": _mtime(stat),
        "text": looks_like_text(target),
        "too_large": stat.st_size > MAX_VIEW_BYTES,
        "content": None,
    }
    if out["text"] and not out["too_large"]:
        out["content"] = target.read_bytes().decode("utf-8", errors="replace")
    return out


def file_for_download(roots: Roots, rel: str | None) -> tuple[Path, str, bool]:
    """(path, file name, is text) for a download."""
    where = resolve(roots, rel)
    if not where.path.is_file():
        raise RawError(where.rel)
    return where.path, where.path.name, looks_like_text(where.path)


# --- house transcripts ----------------------------------------------------------


def is_iso_date(value: str) -> bool:
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%Y-%m-%d") == value
    except ValueError:
        return False


def _transcripts_root(roots: Roots) -> Located | None:
    try:
        where = resolve(roots, TRANSCRIPTS_FOLDER)
    except RawError:
        return None
    return where if where.path.is_dir() else None


def _transcript_files(roots: Roots) -> dict[str, tuple[Path, str]]:
    """date -> (file, client path), for every YYYY-MM-DD.md under house-transcripts (any depth)."""
    base = _transcripts_root(roots)
    if base is None:
        return {}
    found: dict[str, tuple[Path, str]] = {}
    for dirpath, dirnames, filenames in os.walk(base.path):
        dirnames[:] = [d for d in dirnames if not _hidden(d)]
        for name in filenames:
            m = _DATE_FILE.match(name)
            if not m:
                continue
            path = Path(dirpath) / name
            try:
                resolved = path.resolve(strict=True)
            except OSError:
                continue
            real = _allowed(roots, base.root, base.prefix, resolved)
            if real is None or not resolved.is_file():
                continue
            found.setdefault(m.group(1), (resolved, _join(base.prefix, real)))
    return found


def transcript_calendar(roots: Roots) -> dict[str, Any]:
    files = _transcript_files(roots)
    days = []
    for date in sorted(files):
        try:
            size = files[date][0].stat().st_size
        except OSError:
            continue
        days.append({"date": date, "size": size})
    years = sorted({d["date"][:4] for d in days}, reverse=True)
    return {"available": _transcripts_root(roots) is not None, "years": years, "days": days}


@dataclass
class TranscriptLine:
    time: str
    room: str
    text: str
    line: int
    extra: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        text = "\n".join([self.text, *self.extra]) if self.extra else self.text
        return {"time": self.time, "room": self.room, "text": text, "line": self.line}


def _time_key(value: str) -> tuple[int, int, int]:
    parts = [int(p) for p in value.split(":")] + [0]
    return parts[0], parts[1], parts[2]


def parse_transcript(text: str) -> tuple[list[dict[str, Any]], int]:
    """(time-ordered lines, count of lines that matched no entry).

    A line that is not "HH:MM:SS — Room: text" continues the entry above it; headings, front
    matter and blank lines are skipped.
    """
    entries: list[TranscriptLine] = []
    unparsed = 0
    lines = text.splitlines()
    start = 0
    if lines and lines[0].strip() == "---":  # front matter
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                start = i + 1
                break
    for number, line in enumerate(lines[start:], start=start + 1):
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        m = _TRANSCRIPT_LINE.match(line)
        if m:
            hh, rest = m.group(1).split(":", 1)
            entries.append(
                TranscriptLine(
                    time=f"{int(hh):02d}:{rest}",
                    room=m.group(2).strip(),
                    text=m.group(3).strip(),
                    line=number,
                )
            )
        elif entries:
            entries[-1].extra.append(stripped)
        else:
            unparsed += 1
    entries.sort(key=lambda e: (_time_key(e.time), e.line))
    return [e.as_dict() for e in entries], unparsed


def transcript_day(roots: Roots, date: str) -> dict[str, Any]:
    files = _transcript_files(roots)
    if date not in files:
        raise RawError(date)
    path, rel = files[date]
    text = path.read_bytes().decode("utf-8", errors="replace")
    lines, unparsed = parse_transcript(text)
    dates = sorted(files)
    i = dates.index(date)
    rooms: dict[str, int] = {}
    for line in lines:
        rooms[line["room"]] = rooms.get(line["room"], 0) + 1
    return {
        "date": date,
        "path": rel,
        "lines": lines,
        "rooms": [{"name": k, "count": v} for k, v in sorted(rooms.items())],
        "unparsed": unparsed,
        "previous": dates[i - 1] if i > 0 else None,
        "next": dates[i + 1] if i + 1 < len(dates) else None,
    }


# --- grep -----------------------------------------------------------------------


def _search_walk(roots: Roots, base: Located):
    """(dirpath, dirnames, filenames, root, prefix) under base, without following symlinked
    folders, pruning hidden folders and, at the top of the main root, folders a mount replaces.
    Searching the whole area walks every mount after the main root."""
    walks = [base]
    if not base.rel:
        walks += [resolve(roots, name) for name in roots.mounts]
    for where in walks:
        for dirpath, dirnames, filenames in os.walk(where.path, followlinks=False):
            top = not where.prefix and Path(dirpath) == where.root
            dirnames[:] = sorted(
                d for d in dirnames if not _hidden(d) and not (top and d in roots.mounts)
            )
            yield dirpath, dirnames, filenames, where.root, where.prefix


def search(
    roots: Roots,
    query: str,
    *,
    within: str | None = None,
    max_results: int,
    max_seconds: float,
) -> dict[str, Any]:
    """Case-insensitive substring search over text files, bounded by time and result count.

    Walks without following symlinked folders and prunes hidden folders.
    """
    base = resolve(roots, within)
    clean = base.rel
    if not base.path.is_dir():
        raise RawError(clean)
    needle = query.casefold()
    deadline = time.monotonic() + max_seconds
    results: list[dict[str, Any]] = []
    files_scanned = 0
    truncated = timed_out = False
    for dirpath, _dirnames, filenames, root, prefix in _search_walk(roots, base):
        for name in sorted(filenames):
            if truncated or timed_out:
                break
            if time.monotonic() > deadline:
                timed_out = True
                break
            if _hidden(name):
                continue
            path = Path(dirpath) / name
            if path.is_symlink():
                continue
            try:
                if path.stat().st_size > MAX_SEARCH_FILE_BYTES or not looks_like_text(path):
                    continue
                handle = path.open("r", encoding="utf-8", errors="replace")
            except OSError:
                continue
            files_scanned += 1
            rel = _join(prefix, PurePosixPath(path.relative_to(root).as_posix()))
            with handle:
                for number, line in enumerate(handle, start=1):
                    if needle in line.casefold():
                        results.append({"path": rel, "line": number, "text": line.rstrip()[:400]})
                        if len(results) >= max_results:
                            truncated = True
                            break
                    if number % 2000 == 0 and time.monotonic() > deadline:
                        timed_out = True
                        break
        if truncated or timed_out:
            break
    return {
        "query": query,
        "path": clean,
        "results": results,
        "files_scanned": files_scanned,
        "truncated": truncated,
        "timed_out": timed_out,
    }
