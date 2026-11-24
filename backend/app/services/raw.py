"""The raw dumps folder (KNOWLEDGE_RAW_DIR): safe path resolution, listing, reading, the house
transcripts and an on-demand grep.

Everything here is read-only and never touches the index. Paths come from the client relative to
the raw root; `resolve` refuses absolute paths, `..`, hidden segments, anything that resolves
outside the root (symlinks included) and any segment named work-laptop, whatever its case. That
folder holds summaries of work email and Slack, which stay out of this app entirely.
"""

from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from typing import Any

EXCLUDED_SEGMENTS = frozenset({"work-laptop"})
TRANSCRIPTS_FOLDER = "house-transcripts"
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


def is_excluded(name: str) -> bool:
    return name.lower() in EXCLUDED_SEGMENTS


def _hidden(name: str) -> bool:
    return name.startswith(".")


def check_relative(rel: str | None) -> PurePosixPath:
    """Validate a client path before it touches the filesystem."""
    rel = (rel or "").strip()
    if "\x00" in rel or "\\" in rel or rel.startswith("/") or re.match(r"^[A-Za-z]:", rel):
        raise RawError(rel)
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    for part in parts:
        if part == ".." or _hidden(part) or is_excluded(part):
            raise RawError(rel)
    return PurePosixPath(*parts) if parts else PurePosixPath()


def resolve(root: Path, rel: str | None) -> tuple[Path, str]:
    """(absolute path, clean relative path) for rel under root, or RawError."""
    clean = check_relative(rel)
    try:
        target = (root / clean).resolve(strict=True)
    except (OSError, RuntimeError, ValueError) as exc:
        raise RawError(str(clean)) from exc
    if not target.is_relative_to(root):
        raise RawError(str(clean))
    real = target.relative_to(root)
    # A symlink inside the root may still point into an excluded or hidden folder.
    if any(is_excluded(p) or _hidden(p) for p in real.parts):
        raise RawError(str(clean))
    return target, real.as_posix() if real.parts else ""


def _safe_child(root: Path, entry: os.DirEntry) -> Path | None:
    """The resolved child if it may be shown, else None (hidden, excluded or escaping)."""
    if _hidden(entry.name) or is_excluded(entry.name):
        return None
    try:
        target = Path(entry.path).resolve(strict=True)
    except (OSError, RuntimeError):
        return None
    if not target.is_relative_to(root):
        return None
    if any(is_excluded(p) or _hidden(p) for p in target.relative_to(root).parts):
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


def list_dir(root: Path, rel: str | None) -> dict[str, Any]:
    target, clean = resolve(root, rel)
    if not target.is_dir():
        raise RawError(clean)
    entries: list[dict[str, Any]] = []
    with os.scandir(target) as it:
        for entry in it:
            child = _safe_child(root, entry)
            if child is None:
                continue
            try:
                stat = child.stat()
            except OSError:
                continue
            is_dir = child.is_dir()
            entries.append(
                {
                    "name": entry.name,
                    "path": f"{clean}/{entry.name}" if clean else entry.name,
                    "kind": "dir" if is_dir else "file",
                    "size": None if is_dir else stat.st_size,
                    "modified": _mtime(stat),
                    "text": False if is_dir else looks_like_text(child),
                }
            )
    entries.sort(key=lambda e: (e["kind"] != "dir", e["name"].lower()))
    return {
        "path": clean,
        "breadcrumbs": breadcrumbs(clean),
        "entries": entries,
        "has_transcripts": _transcripts_root(root) is not None,
    }


def read_file(root: Path, rel: str | None) -> dict[str, Any]:
    target, clean = resolve(root, rel)
    if not target.is_file():
        raise RawError(clean)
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


def file_for_download(root: Path, rel: str | None) -> tuple[Path, str, bool]:
    """(path, file name, is text) for a download."""
    target, clean = resolve(root, rel)
    if not target.is_file():
        raise RawError(clean)
    return target, target.name, looks_like_text(target)


# --- house transcripts ----------------------------------------------------------


def is_iso_date(value: str) -> bool:
    try:
        return datetime.strptime(value, "%Y-%m-%d").strftime("%Y-%m-%d") == value
    except ValueError:
        return False


def _transcripts_root(root: Path) -> Path | None:
    try:
        target, _ = resolve(root, TRANSCRIPTS_FOLDER)
    except RawError:
        return None
    return target if target.is_dir() else None


def _transcript_files(root: Path) -> dict[str, Path]:
    """date -> file, for every YYYY-MM-DD.md under house-transcripts (any depth)."""
    base = _transcripts_root(root)
    if base is None:
        return {}
    found: dict[str, Path] = {}
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if not _hidden(d) and not is_excluded(d)]
        for name in filenames:
            m = _DATE_FILE.match(name)
            if not m:
                continue
            path = Path(dirpath) / name
            try:
                resolved = path.resolve(strict=True)
            except OSError:
                continue
            if not resolved.is_relative_to(root) or not resolved.is_file():
                continue
            if any(is_excluded(p) or _hidden(p) for p in resolved.relative_to(root).parts):
                continue
            found.setdefault(m.group(1), resolved)
    return found


def transcript_calendar(root: Path) -> dict[str, Any]:
    files = _transcript_files(root)
    days = []
    for date in sorted(files):
        try:
            size = files[date].stat().st_size
        except OSError:
            continue
        days.append({"date": date, "size": size})
    years = sorted({d["date"][:4] for d in days}, reverse=True)
    return {"available": _transcripts_root(root) is not None, "years": years, "days": days}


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


def transcript_day(root: Path, date: str) -> dict[str, Any]:
    files = _transcript_files(root)
    path = files.get(date)
    if path is None:
        raise RawError(date)
    text = path.read_bytes().decode("utf-8", errors="replace")
    lines, unparsed = parse_transcript(text)
    dates = sorted(files)
    i = dates.index(date)
    rooms: dict[str, int] = {}
    for line in lines:
        rooms[line["room"]] = rooms.get(line["room"], 0) + 1
    return {
        "date": date,
        "path": path.relative_to(root).as_posix(),
        "lines": lines,
        "rooms": [{"name": k, "count": v} for k, v in sorted(rooms.items())],
        "unparsed": unparsed,
        "previous": dates[i - 1] if i > 0 else None,
        "next": dates[i + 1] if i + 1 < len(dates) else None,
    }


# --- grep -----------------------------------------------------------------------


def search(
    root: Path,
    query: str,
    *,
    within: str | None = None,
    max_results: int,
    max_seconds: float,
) -> dict[str, Any]:
    """Case-insensitive substring search over text files, bounded by time and result count.

    Walks without following symlinked folders and prunes hidden and excluded folders, so it
    never reads work-laptop.
    """
    base, clean = resolve(root, within)
    if not base.is_dir():
        raise RawError(clean)
    needle = query.casefold()
    deadline = time.monotonic() + max_seconds
    results: list[dict[str, Any]] = []
    files_scanned = 0
    truncated = timed_out = False
    for dirpath, dirnames, filenames in os.walk(base, followlinks=False):
        dirnames[:] = sorted(d for d in dirnames if not _hidden(d) and not is_excluded(d))
        for name in sorted(filenames):
            if truncated or timed_out:
                break
            if time.monotonic() > deadline:
                timed_out = True
                break
            if _hidden(name) or is_excluded(name):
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
            rel = path.relative_to(root).as_posix()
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
