"""Index a vault read-only and print counts and timings only, never note text.

    uv run --project backend python scripts/smoke_index.py /path/to/vault

Writes the index to a temporary directory that is deleted afterwards.
"""

from __future__ import annotations

import sqlite3
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__)
        return 2
    vault = Path(argv[1]).expanduser().resolve()
    if not vault.is_dir():
        print(f"not a directory: {vault}")
        return 2
    from app.index.builder import build_index

    with tempfile.TemporaryDirectory(prefix="knowledge-smoke-") as tmp:
        t0 = time.perf_counter()
        result = build_index(vault, Path(tmp))
        total = time.perf_counter() - t0
        conn = sqlite3.connect(result.index_path)
        by_folder = conn.execute(
            "SELECT folder, COUNT(*) FROM notes GROUP BY folder ORDER BY folder"
        ).fetchall()
        by_type = conn.execute(
            "SELECT type, COUNT(*) FROM notes GROUP BY type ORDER BY COUNT(*) DESC"
        ).fetchall()
        by_kind = conn.execute(
            "SELECT CASE WHEN kind LIKE 'relation:%' THEN 'relation' ELSE kind END AS k, "
            "COUNT(*) FROM links GROUP BY k ORDER BY COUNT(*) DESC"
        ).fetchall()
        aliased = conn.execute("SELECT COUNT(*) FROM links WHERE alias IS NOT NULL").fetchone()[0]
        underscore = conn.execute("SELECT COUNT(*) FROM notes WHERE is_underscore=1").fetchone()[0]
        diary_days = conn.execute("SELECT COUNT(*) FROM notes WHERE is_diary_day=1").fetchone()[0]
        bases = conn.execute(
            "SELECT kind, COUNT(*) FROM bases GROUP BY kind ORDER BY COUNT(*) DESC"
        ).fetchall()
        fm_errors = conn.execute(
            "SELECT COUNT(*) FROM notes WHERE front_matter_error IS NOT NULL"
        ).fetchone()[0]
        t1 = time.perf_counter()
        hits = conn.execute(
            "SELECT COUNT(*) FROM notes_fts WHERE notes_fts MATCH 'the'"
        ).fetchone()[0]
        search_ms = (time.perf_counter() - t1) * 1000
        conn.close()

    print(f"notes: {result.notes}  (diary days {diary_days}, underscore files {underscore})")
    print(f"links: {result.links}  (unresolved {result.unresolved}, aliased {aliased})")
    print(f"observations: {result.observations}")
    print(f"front matter errors: {fm_errors}")
    print(f"index build: {result.seconds:.2f}s (total incl. temp dir {total:.2f}s)")
    print(f"fts sample query: {hits} hits in {search_ms:.1f} ms")
    print("notes by folder:", ", ".join(f"{f or '(root)'}={c}" for f, c in by_folder))
    print("notes by type:", ", ".join(f"{t}={c}" for t, c in by_type))
    print("links by kind:", ", ".join(f"{k}={c}" for k, c in by_kind))
    print("bases by kind:", ", ".join(f"{k}={c}" for k, c in bases))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
