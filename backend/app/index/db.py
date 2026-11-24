"""Read-only connections to the current index.

The builder swaps a new file into place with os.replace, so every request opens its own
connection: an open connection keeps the old inode alive until it closes, and the next request
sees the new index. Opening a SQLite file costs well under a millisecond.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from app.config import settings
from app.index.builder import INDEX_FILENAME


def index_path() -> Path:
    return settings.data_dir / INDEX_FILENAME


def index_exists() -> bool:
    return index_path().exists()


def connect() -> sqlite3.Connection:
    path = index_path()
    uri = f"file:{path.as_posix()}?mode=ro"
    conn = sqlite3.connect(uri, uri=True, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


@contextmanager
def reader() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()
