"""Test configuration: point the app at a scratch copy of the fixture vault and a temp data dir.

The editor tests write through a fake basic-memory (tests/fake_basic_memory.py) that lands files
in the scratch vault, so the fixture vault in the repo is never touched. Its port is reserved
here so KNOWLEDGE_BASIC_MEMORY_URL is known before app.config loads.
"""

from __future__ import annotations

import os
import shutil
import socket
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_VAULT = REPO_ROOT / "tests" / "fixtures" / "vault"

_data_dir = tempfile.mkdtemp(prefix="knowledge-test-")
SCRATCH_VAULT = Path(tempfile.mkdtemp(prefix="knowledge-test-vault-")) / "vault"
shutil.copytree(FIXTURE_VAULT, SCRATCH_VAULT)

# The raw folder (made-up lines only), plus what git can't hold: a binary file, a hidden file
# and symlinks that try to leave the root or reach work-laptop.
FIXTURE_RAW = REPO_ROOT / "tests" / "fixtures" / "raw"
SCRATCH_RAW = SCRATCH_VAULT.parent / "raw"
shutil.copytree(FIXTURE_RAW, SCRATCH_RAW)
(SCRATCH_RAW / "notes" / "photo.bin").write_bytes(b"\x89PNG\r\n\x1a\n\x00\x00binary")
(SCRATCH_RAW / "notes" / ".secret.txt").write_text("hidden quokkafeather\n", encoding="utf-8")
(SCRATCH_RAW / "notes" / "escape.md").symlink_to(SCRATCH_VAULT / "knowledge" / "Alice Example.md")
(SCRATCH_RAW / "notes" / "outside").symlink_to(SCRATCH_VAULT, target_is_directory=True)
(SCRATCH_RAW / "notes" / "sneaky").symlink_to(SCRATCH_RAW / "work-laptop", target_is_directory=True)
(SCRATCH_RAW / "notes" / "inside.md").symlink_to(SCRATCH_RAW / "notes" / "readme.txt")


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


FAKE_BASIC_MEMORY_PORT = _free_port()

os.environ["KNOWLEDGE_ENV"] = "test"
os.environ["KNOWLEDGE_VAULT_PATH"] = str(SCRATCH_VAULT)
os.environ["KNOWLEDGE_DATA_DIR"] = _data_dir
os.environ["KNOWLEDGE_RAW_DIR"] = str(SCRATCH_RAW)
os.environ["KNOWLEDGE_WATCH"] = "false"
os.environ["KNOWLEDGE_DEV_LOGIN"] = "1"
os.environ["KNOWLEDGE_OWNER_EMAIL"] = "owner@example.com"
os.environ["KNOWLEDGE_ALLOWED_EMAILS"] = "viewer@example.com,editor@example.com"
os.environ["KNOWLEDGE_JWT_SECRET"] = "test-secret-not-for-production-use-at-all"
os.environ["KNOWLEDGE_API_KEY_PEPPER"] = "test-pepper-not-for-production-use-at-all"
os.environ["KNOWLEDGE_COOKIE_SECURE"] = "false"
os.environ["KNOWLEDGE_BASIC_MEMORY_URL"] = f"http://127.0.0.1:{FAKE_BASIC_MEMORY_PORT}/mcp"
os.environ["KNOWLEDGE_BASIC_MEMORY_PROJECT"] = "test-project"
os.environ["KNOWLEDGE_BASIC_MEMORY_TIMEOUT_SECONDS"] = "10"
os.environ["KNOWLEDGE_SAVE_SETTLE_SECONDS"] = "3"
