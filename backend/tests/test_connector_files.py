"""The raw_* and template_* tools over the scratch raw folders and vault (tests/conftest.py)."""

from __future__ import annotations

import json

import pytest
from mcp import Client
from mcp.server.mcpserver.exceptions import ToolError

from app.connector import files
from app.connector.server import build_server

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="module")
def server():
    return build_server(None)


async def call(server, name: str, args: dict | None = None):
    async with Client(server) as client:
        res = await client.call_tool(name, args or {})
    text = "\n".join(getattr(b, "text", "") for b in res.content)
    if res.is_error:
        raise ToolError(text)
    return json.loads(text)


async def test_raw_list_top_shows_main_folders_and_work_laptop(server):
    out = await call(server, "raw_list")
    names = {e["name"] for e in out["entries"]}
    assert {"house-transcripts", "notes", "one-off", "work-laptop"} <= names
    work = next(e for e in out["entries"] if e["name"] == "work-laptop")
    assert work["type"] == "dir" and "size" not in work


@pytest.mark.parametrize("path", ["work-laptop", "/05-raw/work-laptop", "05-raw/work-laptop/"])
async def test_raw_list_accepts_seafile_paths_and_uses_the_work_mount(server, path):
    out = await call(server, "raw_list", {"path": path})
    assert out["path"] == "work-laptop"
    names = {e["name"] for e in out["entries"]}
    assert "2026-11-22.md" in names  # the mounted work root, not raw/work-laptop
    assert "2026-11-20.md" not in names
    assert ".hidden.txt" not in names


async def test_raw_list_hides_hidden_and_escaping_entries(server):
    names = {e["name"] for e in (await call(server, "raw_list", {"path": "notes"}))["entries"]}
    assert "readme.txt" in names and "inside.md" in names
    assert not {".secret.txt", "escape.md", "outside", "shadow.md"} & names


@pytest.mark.parametrize(
    "path",
    [
        "../vault/README.md",
        "notes/../../vault/README.md",
        "notes/.secret.txt",
        "notes/escape.md",
        "notes/outside/README.md",
        "notes/shadow.md",
        "work-laptop/to-main.txt",
        "work-laptop/to-vault.md",
        "work-laptop/.hidden.txt",
        "C:/x",
        "notes\\readme.txt",
        "missing.md",
    ],
)
async def test_raw_read_refuses_escapes(server, path):
    with pytest.raises(ToolError, match="Not found"):
        await call(server, "raw_read", {"path": path})


async def test_raw_read_pages_and_binary(server):
    out = await call(server, "raw_read", {"path": "05-raw/house-transcripts/2026/2026-11-20.md"})
    assert out["path"] == "house-transcripts/2026/2026-11-20.md"
    assert out["offset"] == 0 and out["content"] and out["file_truncated_at_bytes"] is None
    page = await call(
        server,
        "raw_read",
        {"path": "house-transcripts/2026/2026-11-20.md", "max_chars": 1000, "offset": 10},
    )
    assert page["content"] == out["content"][10:1010]
    binary = await call(server, "raw_read", {"path": "notes/photo.bin"})
    assert binary["binary"] is True and "content" not in binary
    with pytest.raises(ToolError, match="folder"):
        await call(server, "raw_read", {"path": "notes"})


async def test_raw_read_is_size_capped(server, monkeypatch):
    monkeypatch.setattr(files, "MAX_READ_BYTES", 20)
    out = await call(server, "raw_read", {"path": "house-transcripts/2026/2026-11-20.md"})
    assert out["file_truncated_at_bytes"] == 20 and len(out["content"].encode()) <= 20


async def test_raw_find_newest_first_with_glob_and_since(server):
    out = await call(server, "raw_find", {"name_glob": "2026-11-2*.md"})
    paths = [f["path"] for f in out["files"]]
    assert "work-laptop/2026-11-22.md" in paths
    assert "house-transcripts/2026/2026-11-21.md" in paths
    assert "work-laptop/2026-11-20.md" not in paths  # replaced by the mount
    assert not any("escape" in p or "shadow" in p or "outside" in p for p in paths)
    times = [f["modified"] for f in out["files"]]
    assert times == sorted(times, reverse=True)
    assert (await call(server, "raw_find", {"modified_since": "2999-01-01"}))["count"] == 0
    limited = await call(server, "raw_find", {"limit": 1})
    assert len(limited["files"]) == 1 and limited["truncated"] is True
    with pytest.raises(ToolError, match="ISO date"):
        await call(server, "raw_find", {"modified_since": "last week"})


async def test_raw_search_finds_lines_and_stays_in_bounds(server):
    first = (await call(server, "raw_read", {"path": "house-transcripts/2026/2026-11-20.md"}))[
        "content"
    ]
    word = next(w for w in first.split() if len(w) > 6 and w.isalpha())
    out = await call(server, "raw_search", {"query": word.upper(), "path": "house-transcripts"})
    assert out["matches"] and all(
        m["path"].startswith("house-transcripts/") for m in out["matches"]
    )
    assert (
        await call(
            server,
            "raw_search",
            {"query": word.upper(), "path": "house-transcripts", "case_sensitive": True},
        )
    )["matches"] == [] or word.upper() == word
    found = set()
    for word in ("marmalade", "quokkafeather"):  # also in hidden files and behind symlinks
        found |= {m["path"] for m in (await call(server, "raw_search", {"query": word}))["matches"]}
    assert {"notes/readme.txt", "work-laptop/dumps/summary.txt"} <= found
    assert not any("/." in p or p.startswith(".") for p in found)
    assert not any(n in p for p in found for n in ("escape", "outside", "to-main", "inside"))
    with pytest.raises(ToolError, match="empty"):
        await call(server, "raw_search", {"query": "  "})


async def test_templates_list_and_read(server):
    listed = await call(server, "template_list")
    assert "templates/knowledge.md" in {f["path"] for f in listed["files"]}
    for name in ("knowledge.md", "templates/knowledge.md", "knowledge", "/templates/knowledge.md"):
        out = await call(server, "template_read", {"name": name})
        assert out["path"] == "templates/knowledge.md" and out["content"].startswith("---")
    for bad in ("../README.md", "../02-systems/Home Assistant.md", "", ".obsidian/app.json"):
        with pytest.raises(ToolError):
            await call(server, "template_read", {"name": bad})


async def test_raw_tools_say_so_when_unconfigured(server, monkeypatch):
    monkeypatch.setattr(files.settings, "RAW_DIR", None)
    with pytest.raises(ToolError, match="isn't configured"):
        await call(server, "raw_list")
