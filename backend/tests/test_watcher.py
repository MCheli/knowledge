"""The watcher's file filter and its rebuild path."""

from __future__ import annotations

import shutil
from pathlib import Path

from watchfiles import Change

from app.index.watcher import VaultWatcher, make_filter
from tests.conftest import FIXTURE_VAULT


def test_filter_uses_vault_relative_paths(tmp_path: Path):
    vault = tmp_path / ".hidden" / "vault"  # the vault itself may live under a dotfolder
    f = make_filter(vault)
    assert f(Change.added, str(vault / "knowledge" / "New.md"))
    assert f(Change.modified, str(vault / "03-diary" / "2026" / "11" / "2026-11-23.md"))
    assert not f(Change.added, str(vault / ".obsidian" / "workspace.json"))
    assert not f(Change.added, str(vault / ".obsidian" / "note.md"))
    assert not f(Change.added, str(vault / "knowledge" / "image.png"))
    assert f(Change.added, str(vault / "knowledge" / "new-folder"))  # directories (renames)
    assert f(Change.deleted, str(vault / "knowledge" / "gone.png"))


def test_rebuild_is_serialised_and_tolerates_errors(tmp_path: Path):
    vault = tmp_path / "vault"
    shutil.copytree(FIXTURE_VAULT, vault)
    data = tmp_path / "data"
    w = VaultWatcher(vault, data)
    w.rebuild()
    assert w.rebuilds == 1
    assert (data / "index.sqlite").exists()
    (vault / "knowledge" / "Extra.md").write_text("---\ntitle: Extra\n---\n\n# Extra\n\nHi.\n")
    w.rebuild()
    assert w.rebuilds == 2
    # A vanished vault must not raise; the previous index stays in place.
    shutil.rmtree(vault)
    w.rebuild()
    assert w.rebuilds == 2
    assert (data / "index.sqlite").exists()
