"""The basic-memory MCP client: result and refusal parsing, and real calls against the fake server."""

from __future__ import annotations

import asyncio
import json
import tempfile
from pathlib import Path

import pytest

from app.services import basic_memory
from app.services.basic_memory import (
    BasicMemoryClient,
    BasicMemoryError,
    parse_tool_error,
    parse_tool_result,
    result_payload,
)
from tests.conftest import _free_port
from tests.fake_basic_memory import FakeBasicMemory


def test_parse_tool_error_formats():
    err = parse_tool_error('{"error": "ALREADY_EXISTS", "message": "taken", "try_instead": "edit"}')
    assert err.code == "ALREADY_EXISTS" and err.message == "taken" and err.try_instead == "edit"
    err = parse_tool_error(
        "REVISION_CONFLICT: 'a.md' changed since you read it (current checksum x)"
    )
    assert err.code == "REVISION_CONFLICT" and "changed" in err.message
    err = parse_tool_error("Error executing tool bm_write: 1 validation error for bm_write")
    assert err.code == "INVALID_ARGUMENTS"
    err = parse_tool_error("something odd")
    assert err.code == "OUTCOME_UNKNOWN"
    # A refusal rendered with a prefix before the JSON still parses.
    err = parse_tool_error('Error: {"error": "NOT_FOUND", "message": "gone"}')
    assert err.code == "NOT_FOUND"


def test_result_payload_shapes():
    assert parse_tool_result('{"action": "created"}') == {"action": "created"}
    assert parse_tool_result("Created x.md") == {"text": "Created x.md"}
    assert result_payload({"action": "edited"}, "") == {"action": "edited"}
    assert result_payload({"result": '{"action": "edited"}'}, "") == {"action": "edited"}
    # basic-memory 1.0.0 (FastMCP 4) wraps the bm_write / bm_edit dict as {"result": {...}}.
    assert result_payload({"result": {"action": "edited", "checksum": "c"}}, "") == {
        "action": "edited",
        "checksum": "c",
    }
    assert result_payload(None, '{"action": "edited"}') == {"action": "edited"}


def test_unconfigured_client_raises_not_configured():
    c = BasicMemoryClient(url="", project="p")
    assert c.configured is False
    with pytest.raises(BasicMemoryError) as exc:
        asyncio.run(c.write_note("a.md", "x", overwrite=False))
    assert exc.value.code == basic_memory.NOT_CONFIGURED


@pytest.fixture(scope="module")
def fake_server():
    vault = Path(tempfile.mkdtemp(prefix="bm-client-vault-"))
    fake = FakeBasicMemory(vault, "proj", write_delay=0.0)
    port = _free_port()
    fake.start(port)
    yield fake, f"http://127.0.0.1:{port}/mcp", vault
    fake.stop()


def test_write_edit_read_against_the_fake_server(fake_server):
    fake, url, vault = fake_server
    c = BasicMemoryClient(url=url, project="proj", timeout=10)

    async def run():
        names = await c.list_tool_names()
        assert names == ["bm_edit", "bm_read", "bm_write"]
        created = await c.write_note(
            "notes/Plan.md", "---\ntitle: Plan\n---\n\n# Plan\n", overwrite=False
        )
        assert created.action == "created" and created.file_path == "notes/Plan.md"
        assert created.permalink == "notes/plan" and created.checksum
        # basic-memory refuses to replace without overwrite.
        with pytest.raises(BasicMemoryError) as exc:
            await c.write_note("notes/Plan.md", "x", overwrite=False)
        assert exc.value.code == basic_memory.ALREADY_EXISTS and exc.value.try_instead
        updated = await c.write_note(
            "notes/Plan.md", "---\ntitle: Plan\n---\n\n# Plan\n\nv2\n", overwrite=True
        )
        assert updated.action == "updated"
        edited = await c.edit_note("notes/Plan.md", "append", content="- [idea] more")
        assert edited.action == "edited"
        meta = await c.read_meta("notes/Plan.md")
        assert meta["file_path"] == "notes/Plan.md" and meta["checksum"] == edited.checksum
        with pytest.raises(BasicMemoryError) as exc:
            await c.edit_note("notes/Missing.md", "append", content="x")
        assert exc.value.code == basic_memory.NOT_FOUND
        # Wrong project: the fake refuses before touching anything.
        with pytest.raises(BasicMemoryError) as exc:
            await BasicMemoryClient(url=url, project="nope", timeout=10).read_meta("notes/Plan.md")
        assert exc.value.code == basic_memory.NOT_FOUND

    asyncio.run(run())
    text = (vault / "notes" / "Plan.md").read_text()
    assert "permalink: notes/plan" in text and "- [idea] more" in text
    assert [name for name, _ in fake.calls] == [
        "bm_write",
        "bm_write",
        "bm_write",
        "bm_edit",
        "bm_read",
        "bm_edit",
        "bm_read",
    ]
    assert json.dumps(fake.calls[0][1]) == '{"identifier": "notes/Plan.md", "overwrite": false}'


def test_unreachable_server_is_unavailable():
    c = BasicMemoryClient(url=f"http://127.0.0.1:{_free_port()}/mcp", project="p", timeout=2)
    with pytest.raises(BasicMemoryError) as exc:
        asyncio.run(c.read_meta("x.md"))
    assert exc.value.code == basic_memory.UNAVAILABLE
