"""The SQLite index: walking, link resolution, counts, rebuilds and renames."""

from __future__ import annotations

import os
import shutil
import sqlite3
import threading
import time
from pathlib import Path

import pytest

from app.index import builder
from app.index.builder import build_index, iter_markdown_files
from app.vault.resolver import LinkResolver
from tests.conftest import FIXTURE_VAULT


@pytest.fixture(scope="module")
def index(tmp_path_factory):
    data = tmp_path_factory.mktemp("index")
    result = build_index(FIXTURE_VAULT, data)
    conn = sqlite3.connect(result.index_path)
    conn.row_factory = sqlite3.Row
    yield conn, result
    conn.close()


def test_walk_skips_dotfolders_and_non_markdown():
    rels = [rel for rel, _ in iter_markdown_files(FIXTURE_VAULT)]
    assert "knowledge/Alice Example.md" in rels
    assert not any(r.startswith(".obsidian") for r in rels)
    assert "notes.txt" not in rels
    assert "03-diary/_state.md" in rels  # underscore files are indexed (ranked low later)


def test_counts(index):
    conn, result = index
    assert result.notes == 48
    assert result.observations == 30
    assert conn.execute("SELECT COUNT(*) FROM notes WHERE is_diary_day=1").fetchone()[0] == 5
    assert conn.execute("SELECT COUNT(*) FROM notes WHERE is_underscore=1").fetchone()[0] == 3
    assert result.seconds < 5


def test_resolution_by_basename_case_insensitive_alias_and_date(index):
    conn, _ = index
    rows = conn.execute(
        "SELECT target_raw, target FROM links WHERE source='knowledge/Mystery Gadget.md'"
    ).fetchall()
    got = {r["target_raw"]: r["target"] for r in rows}
    assert got["alice example"] == "knowledge/Alice Example.md"
    assert got["Ali"] == "knowledge/Alice Example.md"
    assert got["A. Example"] == "knowledge/Alice Example.md"
    assert got["2026-11-20"] == "03-diary/2026/11/2026-11-20.md"
    assert got["Nobody Here"] is None


def test_unresolved_links_are_counted(index):
    conn, result = index
    unresolved = conn.execute("SELECT target_raw FROM links WHERE target IS NULL").fetchall()
    raws = {r["target_raw"] for r in unresolved}
    assert "Nobody Here" in raws
    assert "Example County" in raws
    assert result.unresolved == len(unresolved)


def test_link_kinds(index):
    conn, _ = index
    kinds = conn.execute(
        "SELECT kind, COUNT(*) AS c FROM links WHERE source='knowledge/Alice Example.md' GROUP BY kind"
    ).fetchall()
    kinds = {r["kind"]: r["c"] for r in kinds}
    assert kinds["category"] == 2
    assert kinds["relation:family_of"] == 1
    assert kinds["inline"] >= 3


def test_backlink_context_is_the_sentence(index):
    conn, _ = index
    rows = conn.execute(
        "SELECT source, context FROM links WHERE target='knowledge/Kei Truck.md' AND source LIKE '03-diary/%'"
    ).fetchall()
    by_source = {r["source"]: r["context"] for r in rows}
    assert "03-diary/2026/11/2026-11-20.md" in by_source
    assert "hardware store" in by_source["03-diary/2026/11/2026-11-20.md"]


def test_note_maps_include_the_map_itself(index):
    conn, _ = index
    rows = conn.execute("SELECT path, via FROM note_maps WHERE map='Vehicles'").fetchall()
    got = {r["path"]: r["via"] for r in rows}
    assert got["knowledge/Kei Truck.md"] == "category"
    assert got["knowledge/Old Hatchback.md"] == "category"
    assert got["maps/Vehicles.md"] == "self"


def test_note_maps_store_the_resolved_map_title(index):
    """Notes say "People"; the map file is "People Hub.md". Membership lands under the title."""
    conn, _ = index
    rows = conn.execute("SELECT path, via FROM note_maps WHERE map='People Hub'").fetchall()
    got = {r["path"]: r["via"] for r in rows}
    assert got == {
        "knowledge/Alice Example.md": "category",
        "knowledge/Bob Example.md": "category",
        "knowledge/Sam Example.md": "category",  # says both "People" and "People Hub": one row
        "maps/People Hub.md": "self",
    }
    assert conn.execute("SELECT COUNT(*) FROM note_maps WHERE map='People'").fetchone()[0] == 0
    # Both spellings of the Health map resolve to the same title.
    health = conn.execute(
        "SELECT path FROM note_maps WHERE map='Health Hub' AND via='category' ORDER BY path"
    ).fetchall()
    assert [r["path"] for r in health] == [
        "knowledge/Allergy List.md",
        "knowledge/Blood Pressure Log.md",
    ]
    # The lookup table knows every name the map answers to.
    keys = {
        r["key"] for r in conn.execute("SELECT key FROM map_names WHERE path='maps/People Hub.md'")
    }
    assert keys == {"people hub", "people", "people map"}
    # Category links resolve to the renamed map file, so the graph keeps its category edges.
    target = conn.execute(
        "SELECT target FROM links WHERE source='knowledge/Alice Example.md' "
        "AND kind='category' AND target_raw='People'"
    ).fetchone()[0]
    assert target == "maps/People Hub.md"


def test_fts_table_covers_title_aliases_body(index):
    conn, _ = index
    hit = conn.execute("SELECT path FROM notes_fts WHERE notes_fts MATCH 'aliases:ali'").fetchall()
    assert [r["path"] for r in hit] == ["knowledge/Alice Example.md"]
    hit = conn.execute("SELECT path FROM notes_fts WHERE notes_fts MATCH 'mulch'").fetchall()
    assert "03-diary/2026/11/2026-11-20.md" in {r["path"] for r in hit}


def test_bases_are_recorded(index):
    conn, _ = index
    kinds = conn.execute("SELECT kind, COUNT(*) AS c FROM bases GROUP BY kind").fetchall()
    kinds = {r["kind"]: r["c"] for r in kinds}
    assert kinds["diary_backlinks"] == 7
    assert kinds["map_table"] == 15
    assert kinds["unsupported"] == 1


def test_rebuild_after_rename_is_consistent(tmp_path):
    vault = tmp_path / "vault"
    shutil.copytree(FIXTURE_VAULT, vault)
    data = tmp_path / "data"
    first = build_index(vault, data)
    assert first.notes == 48
    # Rename a note: links to the old basename go unresolved, the alias still resolves.
    (vault / "knowledge/Alice Example.md").rename(vault / "knowledge/Alice Renamed.md")
    second = build_index(vault, data)
    assert second.notes == 48
    conn = sqlite3.connect(second.index_path)
    assert (
        conn.execute(
            "SELECT COUNT(*) FROM notes WHERE path='knowledge/Alice Example.md'"
        ).fetchone()[0]
        == 0
    )
    assert (
        conn.execute(
            "SELECT COUNT(*) FROM notes WHERE path='knowledge/Alice Renamed.md'"
        ).fetchone()[0]
        == 1
    )
    alias_hit = conn.execute(
        "SELECT target FROM links WHERE target_raw='Ali' AND source='knowledge/Mystery Gadget.md'"
    ).fetchone()[0]
    assert alias_hit == "knowledge/Alice Renamed.md"
    assert second.unresolved > first.unresolved
    conn.close()
    assert not list(data.glob("index.sqlite*.tmp"))


def test_resolver_prefers_basename_over_alias_and_handles_paths():
    r = LinkResolver.build(
        [
            ("knowledge/Alice Example.md", ["Ali"]),
            ("knowledge/Ali.md", []),
            ("03-diary/2026/11/2026-11-20.md", []),
        ]
    )
    assert r.resolve("Ali") == "knowledge/Ali.md"  # a real file named Ali wins over an alias
    assert r.resolve("ALICE   example") == "knowledge/Alice Example.md"
    assert r.resolve("knowledge/Alice Example") == "knowledge/Alice Example.md"
    assert r.resolve("knowledge/Alice Example.md") == "knowledge/Alice Example.md"
    assert r.resolve("2026-11-20") == "03-diary/2026/11/2026-11-20.md"
    assert r.resolve("") is None
    assert r.resolve("Missing") is None


def test_build_index_requires_a_directory(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        build_index(tmp_path / "missing", tmp_path / "data").notes  # noqa: B018


# Two copies of the app share one data dir during a rolling update (old and new pod), and each
# builds the index at startup and on every vault change. Their builds must not collide.


def _count_notes(index_path: Path) -> int:
    conn = sqlite3.connect(index_path)
    try:
        return conn.execute("SELECT COUNT(*) FROM notes").fetchone()[0]
    finally:
        conn.close()


def test_a_build_finishing_inside_another_does_not_break_it(tmp_path, monkeypatch):
    """Copy B builds and swaps in its index while copy A's is written but not yet swapped.

    With one shared temp file, B overwrote A's file and moved it away, so A's swap failed.
    """
    data = tmp_path / "data"
    real_write = builder.write_index
    tmp_paths: list[Path] = []

    def write_then_let_the_other_copy_build(notes, resolver, out_path):
        tmp_paths.append(out_path)
        counts = real_write(notes, resolver, out_path)
        if len(tmp_paths) == 1:
            build_index(FIXTURE_VAULT, data)  # the other copy, start to finish
        return counts

    monkeypatch.setattr(builder, "write_index", write_then_let_the_other_copy_build)
    result = build_index(FIXTURE_VAULT, data)
    assert len(tmp_paths) == 2 and tmp_paths[0] != tmp_paths[1]
    assert result.notes == 48
    assert _count_notes(data / "index.sqlite") == 48
    assert not list(data.glob("index.sqlite*.tmp"))


def test_concurrent_builds_all_succeed(tmp_path):
    data = tmp_path / "data"
    errors: list[BaseException] = []

    def run():
        try:
            for _ in range(3):
                build_index(FIXTURE_VAULT, data)
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=run) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    assert _count_notes(data / "index.sqlite") == 48
    assert not list(data.glob("index.sqlite*.tmp"))


def test_temp_file_is_named_per_process(tmp_path):
    first = builder._new_tmp_path(tmp_path)
    second = builder._new_tmp_path(tmp_path)
    assert first != second
    for path in (first, second):
        assert path.parent == tmp_path
        assert path.name.startswith(f"index.sqlite.{os.getpid()}.")
        assert path.name.endswith(".tmp")


def test_failed_build_removes_its_temp_file(tmp_path, monkeypatch):
    data = tmp_path / "data"

    def boom(notes, resolver, out_path):
        out_path.write_bytes(b"half-built")
        raise RuntimeError("disk full")

    monkeypatch.setattr(builder, "write_index", boom)
    with pytest.raises(RuntimeError):
        build_index(FIXTURE_VAULT, data)
    assert not list(data.glob("index.sqlite*.tmp"))


def test_only_stale_temp_files_are_cleaned_up(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    old = time.time() - builder.STALE_TMP_SECONDS - 60
    stale = data / "index.sqlite.123.abc.tmp"
    legacy = data / "index.sqlite.tmp"  # the old shared name
    in_progress = data / "index.sqlite.456.def.tmp"  # another copy's build, just started
    for path in (stale, legacy, in_progress):
        path.write_bytes(b"x")
    for path in (stale, legacy):
        os.utime(path, (old, old))
    build_index(FIXTURE_VAULT, data)
    assert not stale.exists() and not legacy.exists()
    assert in_progress.exists()
