"""Walk the vault, parse every note and write a fresh SQLite index.

The build writes to a temporary file next to the index and swaps it in atomically, so readers
never see a half-built index. A full rebuild of ~3,000 notes takes seconds.

Each build gets its own temporary file (index.sqlite.<pid>.<random>.tmp), so two copies of the
app sharing one data dir (the old and new pod during a rolling update) or two overlapping builds
never write, delete or swap in each other's half-built file. The last finished build wins.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import tempfile
import time
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from app.index import set_status
from app.index.schema import SCHEMA
from app.vault.maps import MapNames, norm
from app.vault.parser import ParsedNote, parse_note
from app.vault.resolver import LinkResolver

logger = logging.getLogger("knowledge.index")

INDEX_FILENAME = "index.sqlite"
# A build's temporary file left behind by a killed process is removed after this long.
STALE_TMP_SECONDS = 3600


@dataclass
class BuildResult:
    notes: int
    links: int
    unresolved: int
    observations: int
    seconds: float
    index_path: Path


def iter_markdown_files(vault: Path) -> Iterator[tuple[str, Path]]:
    """Yield (vault-relative posix path, absolute path) for every .md file outside dotfolders."""
    for root, dirs, files in os.walk(vault):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for name in sorted(files):
            if not name.endswith(".md") or name.startswith("."):
                continue
            abs_path = Path(root) / name
            rel = abs_path.relative_to(vault).as_posix()
            yield rel, abs_path


def read_note(rel: str, abs_path: Path) -> ParsedNote | None:
    try:
        text = abs_path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        logger.warning("Skipping %s: %s", rel, exc)
        return None
    try:
        return parse_note(rel, text)
    except Exception as exc:  # noqa: BLE001 - one bad note must not stop the build
        logger.warning("Failed to parse %s: %s", rel, exc)
        return None


def parse_vault(vault: Path) -> list[tuple[ParsedNote, os.stat_result]]:
    notes: list[tuple[ParsedNote, os.stat_result]] = []
    for rel, abs_path in iter_markdown_files(vault):
        note = read_note(rel, abs_path)
        if note is None:
            continue
        try:
            st = abs_path.stat()
        except OSError:
            continue
        notes.append((note, st))
    return notes


def build_resolver(notes: list[ParsedNote]) -> LinkResolver:
    return LinkResolver.build((n.path, n.aliases) for n in notes)


def _fts_body(note: ParsedNote) -> str:
    """Body text for search: no front matter, no code fences, wikilinks as display text."""
    from app.vault.parser import plain_text

    parts = []
    for section in note.sections:
        for line in section.lines:
            stripped = line.lstrip()
            if stripped.startswith(("```", "~~~")):
                continue
            if stripped.startswith("#"):
                line = stripped.lstrip("#").strip()
            parts.append(line)
    return plain_text("\n".join(parts))


def _year(note: ParsedNote) -> int | None:
    for candidate in (note.date, note.updated):
        if candidate and len(candidate) >= 4 and candidate[:4].isdigit():
            return int(candidate[:4])
    return None


def write_index(
    notes: list[tuple[ParsedNote, os.stat_result]],
    resolver: LinkResolver,
    out_path: Path,
) -> tuple[int, int, int]:
    """Write a fresh index to out_path. Returns (links, unresolved, observations)."""
    if out_path.exists():
        out_path.unlink()
    conn = sqlite3.connect(out_path)
    try:
        conn.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;")
        conn.executescript(SCHEMA)
        n_links = n_unresolved = n_obs = 0
        names = MapNames.from_notes(n for n, _ in notes)
        conn.executemany(
            "INSERT INTO map_names (key, path, title, title_key) VALUES (?,?,?,?)", names.rows()
        )
        for note, st in notes:
            conn.execute(
                """INSERT INTO notes (path, basename, folder, title, heading, type, status,
                   updated, date, year, is_diary_day, is_underscore, maps, tags, aliases,
                   properties, summary, summary_short, word_count, mtime, size,
                   front_matter_error)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    note.path,
                    note.basename,
                    note.folder,
                    note.title,
                    note.heading,
                    note.type,
                    note.status,
                    note.updated,
                    note.date,
                    _year(note),
                    int(note.is_diary_day),
                    int(note.is_underscore),
                    json.dumps(note.maps),
                    json.dumps(note.tags),
                    json.dumps(note.aliases),
                    json.dumps(note.properties, default=str),
                    note.summary,
                    note.summary_short,
                    note.word_count,
                    st.st_mtime,
                    st.st_size,
                    note.front_matter_error,
                ),
            )
            # Membership is stored under the map's own title, whatever name the note used, so
            # "People" and "People Hub" land in one row.
            canonical = names.resolve_all(note.maps)
            for m in canonical:
                conn.execute(
                    "INSERT INTO note_maps (path, map, key, via) VALUES (?,?,?,?)",
                    (note.path, m, norm(m), "category"),
                )
            if note.type == "map" and norm(note.title) not in {norm(m) for m in canonical}:
                conn.execute(
                    "INSERT INTO note_maps (path, map, key, via) VALUES (?,?,?,?)",
                    (note.path, note.title, norm(note.title), "self"),
                )
            for tag in dict.fromkeys(note.tags):
                conn.execute("INSERT INTO note_tags (path, tag) VALUES (?,?)", (note.path, tag))
            for link in note.links:
                target = None
                if link.kind == "category":  # [[People]] in `categories` means the People map
                    target = names.path_for(link.target_raw)
                if target is None:
                    target = resolver.resolve(link.target_raw)
                if target is None:
                    n_unresolved += 1
                n_links += 1
                conn.execute(
                    """INSERT INTO links (source, target, target_raw, alias, kind, line,
                       section, context) VALUES (?,?,?,?,?,?,?,?)""",
                    (
                        note.path,
                        target,
                        link.target_raw,
                        link.alias,
                        link.kind,
                        link.line,
                        link.section,
                        link.context,
                    ),
                )
            for obs in note.observations:
                n_obs += 1
                conn.execute(
                    "INSERT INTO observations (path, category, text, position) VALUES (?,?,?,?)",
                    (note.path, obs.category, obs.text, obs.position),
                )
            for base in note.bases:
                conn.execute(
                    "INSERT INTO bases (path, position, kind, map_name, spec) VALUES (?,?,?,?,?)",
                    (
                        note.path,
                        base.position,
                        base.kind,
                        base.map_name,
                        json.dumps(
                            {
                                "kind": base.kind,
                                "map_name": base.map_name,
                                "order": base.order,
                                "sort": base.sort,
                                "name": base.name,
                                "raw": base.raw,
                            }
                        ),
                    ),
                )
            conn.execute(
                "INSERT INTO notes_fts (path, title, aliases, body) VALUES (?,?,?,?)",
                (note.path, note.title, " ; ".join(note.aliases), _fts_body(note)),
            )
        conn.execute(
            "INSERT INTO meta (key, value) VALUES ('built_at', ?)",
            (time.strftime("%FT%T%z"),),
        )
        conn.commit()
        return n_links, n_unresolved, n_obs
    finally:
        conn.close()


def _new_tmp_path(data_dir: Path) -> Path:
    """A temporary index path that belongs to this build alone (created empty, mode 0600)."""
    fd, name = tempfile.mkstemp(
        prefix=f"{INDEX_FILENAME}.{os.getpid()}.", suffix=".tmp", dir=data_dir
    )
    os.close(fd)
    return Path(name)


def _remove_stale_tmp(data_dir: Path) -> None:
    """Remove temporary index files that no build has touched for STALE_TMP_SECONDS.

    Only old ones: a fresh one may be another copy's build in progress.
    """
    cutoff = time.time() - STALE_TMP_SECONDS
    for path in data_dir.glob(f"{INDEX_FILENAME}*.tmp"):
        try:
            if path.stat().st_mtime < cutoff:
                path.unlink()
        except FileNotFoundError:
            pass


def build_index(vault: Path, data_dir: Path) -> BuildResult:
    """Full rebuild: parse the vault, write a temporary file of its own, swap it into place."""
    if not vault.is_dir():
        raise FileNotFoundError(f"vault path is not a directory: {vault}")
    started = time.perf_counter()
    data_dir.mkdir(parents=True, exist_ok=True)
    notes = parse_vault(vault)
    resolver = build_resolver([n for n, _ in notes])
    final = data_dir / INDEX_FILENAME
    _remove_stale_tmp(data_dir)
    tmp = _new_tmp_path(data_dir)
    try:
        n_links, n_unresolved, n_obs = write_index(notes, resolver, tmp)
        os.replace(tmp, final)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    seconds = time.perf_counter() - started
    result = BuildResult(len(notes), n_links, n_unresolved, n_obs, seconds, final)
    set_status(
        built=True,
        notes=result.notes,
        links=result.links,
        unresolved_links=result.unresolved,
        observations=result.observations,
        build_seconds=round(seconds, 3),
    )
    logger.info(
        "Indexed %d notes, %d links (%d unresolved), %d observations in %.2fs",
        result.notes,
        result.links,
        result.unresolved,
        result.observations,
        seconds,
    )
    return result
