"""Keep the index live: watch the vault with watchfiles and rebuild after a quiet period.

A full rebuild is cheap (seconds) and makes renames, moves and bulk syncs trivially correct:
whatever the file system looks like after the debounce window is what gets indexed. Only one
rebuild runs at a time; changes that land during a rebuild trigger one more.
"""

from __future__ import annotations

import logging
import threading
from pathlib import Path

from watchfiles import Change, watch

from app.index import set_status
from app.index.builder import build_index

logger = logging.getLogger("knowledge.watch")


def make_filter(vault: Path):
    """Only Markdown files (and directories, for renames) outside dotfolders of the vault.

    The dotfolder check runs on the vault-relative path: the vault itself may live under a
    dotfolder (e.g. a checkout in .claude/worktrees) and that must not silence every event.
    """

    def is_relevant(change: Change, path: str) -> bool:
        p = Path(path)
        try:
            rel = p.relative_to(vault)
        except ValueError:
            rel = p
        if any(part.startswith(".") for part in rel.parts):
            return False
        return path.endswith(".md") or change == Change.deleted or p.suffix == ""

    return is_relevant


class VaultWatcher:
    def __init__(self, vault: Path, data_dir: Path, debounce_ms: int = 1500) -> None:
        self.vault = vault
        self.data_dir = data_dir
        self.debounce_ms = debounce_ms
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self.rebuilds = 0

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="vault-watcher", daemon=True)
        self._thread.start()
        logger.info("Watching %s for changes (debounce %d ms)", self.vault, self.debounce_ms)

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def rebuild(self) -> None:
        """Rebuild now (serialised). Used by the watcher and the owner's force-rebuild endpoint."""
        with self._lock:
            set_status(rebuilding=True)
            try:
                build_index(self.vault, self.data_dir)
                self.rebuilds += 1
            except Exception:  # noqa: BLE001
                logger.exception("Index rebuild failed; keeping the previous index")
            finally:
                set_status(rebuilding=False)

    def _run(self) -> None:
        try:
            for changes in watch(
                self.vault,
                watch_filter=make_filter(self.vault),
                debounce=self.debounce_ms,
                step=200,
                stop_event=self._stop,
                rust_timeout=1000,
            ):
                if self._stop.is_set():
                    break
                logger.info("Vault changed (%d events); rebuilding index", len(changes))
                self.rebuild()
        except Exception:  # noqa: BLE001
            logger.exception("Vault watcher stopped")
