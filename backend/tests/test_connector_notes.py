"""The notes_* tools against a fake in-memory basic-memory (ported from homelab-mcp's tests)."""

from __future__ import annotations

import json

import pytest
from mcp import Client
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from app.connector import notes as notes_mod
from app.connector.notes import NotesBridge, NotesError, register_notes_tools, render
from app.connector.server import build_server

NOTES_READ_TOOLS = {
    "notes_search",
    "notes_read",
    "notes_list",
    "notes_find",
    "notes_context",
    "notes_recent",
}
NOTES_WRITE_TOOLS = {"notes_write", "notes_edit"}
NOTES_TOOLS = NOTES_READ_TOOLS | NOTES_WRITE_TOOLS
FILE_TOOLS = {"raw_list", "raw_find", "raw_read", "raw_search", "template_list", "template_read"}

pytestmark = pytest.mark.anyio


@pytest.fixture
def anyio_backend():
    return "asyncio"


BM_WRITE_TOOLS = ("bm_write", "bm_edit")  # forwarded as notes_write / notes_edit
BM_BLOCKED_TOOLS = ("bm_delete", "bm_move")  # upstream has them; never reachable


def make_fake_basic_memory(calls: list, version: str = "1.0.0") -> MCPServer:
    """An MCPServer that looks like basic-memory: read tools, write tools, and bm_project
    (1.0.0) or bm_recent / bm_project_list / bm_project_create (1.1.0, no bm_project)."""
    fake = MCPServer("fake-basic-memory")

    def read_tool(tool_name):
        # Every default is None so that only the arguments actually sent are recorded.
        async def fn(
            project: str,
            query: str | None = None,
            mode: str | None = None,
            path: str | None = None,
            since: str | None = None,
            lines: int | None = None,
            max_matches: int | None = None,
            filters: dict | None = None,
            note_types: list[str] | None = None,
            identifier: str | None = None,
            compact: bool | None = None,
            page: int | None = None,
            page_size: int | None = None,
            output_format: str | None = None,
            section: str | None = None,
            start_line: int | None = None,
            end_line: int | None = None,
            max_tokens: int | None = None,
            include_frontmatter: bool | None = None,
            include_content: bool | None = None,
            glob: str | None = None,
            sort: str | None = None,
            name: str | None = None,
            fields: list[str] | None = None,
            depth: int | None = None,
            max_related: int | None = None,
            items: list[str] | None = None,
            command: str | None = None,
        ) -> str:
            received = dict(locals())
            calls.append(
                (
                    tool_name,
                    {
                        k: v
                        for k, v in received.items()
                        if v is not None and k not in ("tool_name", "calls")
                    },
                )
            )
            if identifier == "missing.md":
                raise ToolError("Note not found: missing.md")
            return f"{tool_name} in {project}: " + (query or identifier or path or command or "")

        fake.add_tool(fn, name=tool_name, structured_output=False)

    project_tools = {
        "1.0.0": ("bm_project",),
        "1.1.0": ("bm_recent", "bm_project_list", "bm_project_create"),
    }[version]
    for tool_name in ("bm_search", "bm_read", "bm_list", "bm_find", "bm_context") + project_tools:
        read_tool(tool_name)

    def write_tool(tool_name):
        async def fn(
            project: str,
            identifier: str | None = None,
            content: str | None = None,
            command: str | None = None,
            title: str | None = None,
            directory: str | None = None,
            note_type: str | None = None,
            tags: list[str] | str | None = None,
            metadata: dict | None = None,
            overwrite: bool | None = None,
            expected_checksum: str | None = None,
            section: str | None = None,
            find_text: str | None = None,
            expected_replacements: int | None = None,
            replace_subsections: bool | None = None,
            output_format: str | None = None,
        ) -> str:
            received = dict(locals())
            calls.append(
                (
                    tool_name,
                    {
                        k: v
                        for k, v in received.items()
                        if v is not None and k not in ("tool_name", "calls")
                    },
                )
            )
            return f"{tool_name} in {project}: {identifier or title}"

        fake.add_tool(fn, name=tool_name, structured_output=False)

    for tool_name in BM_WRITE_TOOLS + BM_BLOCKED_TOOLS:
        write_tool(tool_name)
    return fake


class Notes:
    def __init__(self, version: str = "1.0.0"):
        self.calls: list = []
        self.fake = make_fake_basic_memory(self.calls, version)
        self.bridge = NotesBridge(self.fake, project="main", timeout=10)
        self.server = build_server(self.bridge)


@pytest.fixture
def notes() -> Notes:
    return Notes()


def one_call(n: Notes):
    assert len(n.calls) == 1, n.calls
    return n.calls[0]


async def call(n: Notes, name: str, args: dict) -> str:
    """Call a tool over a real (in-memory) MCP session; a tool error raises ToolError."""
    async with Client(n.server) as client:
        res = await client.call_tool(name, args)
    text = "\n".join(getattr(b, "text", "") for b in res.content)
    if res.is_error:
        raise ToolError(text)
    return text


async def list_tools(n: Notes) -> dict:
    async with Client(n.server) as client:
        return {t.name: t for t in (await client.list_tools()).tools}


async def test_registered_tools(notes):
    listed = await list_tools(notes)
    assert set(listed) == NOTES_TOOLS | FILE_TOOLS
    for name in NOTES_READ_TOOLS | FILE_TOOLS:
        assert listed[name].annotations.read_only_hint is True
    for name in NOTES_WRITE_TOOLS:  # the acting tools
        assert listed[name].annotations.read_only_hint is False
        assert listed[name].annotations.destructive_hint is True
    for name in listed:  # only the notes can be written, and nothing is ever deleted or moved
        assert not any(w in name for w in ("delete", "move", "create", "bm_"))
        assert ("write" in name or "edit" in name) == (name in NOTES_WRITE_TOOLS)
    for name in NOTES_TOOLS:  # callers never pick the project
        assert not {"project", "projects", "all_projects"} & set(
            listed[name].input_schema["properties"]
        )
    instructions = notes.server.instructions or ""
    assert "notes_write" in instructions and "backup" in instructions and "raw_read" in instructions


async def test_tool_schemas_match_homelab_mcp(notes):
    """Same parameter names, defaults and required lists as homelab-mcp's tools."""
    listed = await list_tools(notes)
    expected = {
        "notes_search": (
            set(),
            {
                "query",
                "mode",
                "path",
                "since",
                "lines",
                "max_matches",
                "filters",
                "note_types",
                "identifier",
                "compact",
                "page",
                "page_size",
                "output_format",
            },
        ),
        "notes_read": (
            {"identifier"},
            {
                "identifier",
                "section",
                "start_line",
                "end_line",
                "max_tokens",
                "include_frontmatter",
                "include_content",
                "output_format",
            },
        ),
        "notes_list": (set(), {"path", "glob", "sort", "page", "page_size", "output_format"}),
        "notes_find": (
            set(),
            {"path", "name", "filters", "fields", "depth", "page", "page_size", "output_format"},
        ),
        "notes_context": (
            {"identifier"},
            {
                "identifier",
                "depth",
                "since",
                "max_related",
                "compact",
                "page",
                "page_size",
                "output_format",
            },
        ),
        "notes_recent": (set(), {"since", "items", "page", "page_size", "output_format"}),
        "notes_write": (
            {"content"},
            {
                "content",
                "identifier",
                "title",
                "directory",
                "note_type",
                "tags",
                "metadata",
                "overwrite",
                "expected_checksum",
                "output_format",
            },
        ),
        "notes_edit": (
            {"identifier", "command"},
            {
                "identifier",
                "command",
                "content",
                "section",
                "find_text",
                "expected_replacements",
                "replace_subsections",
                "metadata",
                "expected_checksum",
                "output_format",
            },
        ),
    }
    for name, (required, props) in expected.items():
        schema = listed[name].input_schema
        assert set(schema.get("required", [])) == required, name
        assert set(schema["properties"]) == props, name
    assert listed["notes_context"].input_schema["properties"]["output_format"]["default"] == "json"
    assert listed["notes_list"].input_schema["properties"]["path"]["default"] == "/"
    assert "Search Mark's notes" in listed["notes_search"].description


async def test_notes_search_forwards_with_project_pinned(notes):
    out = await call(notes, "notes_search", {"query": "Mac mini", "lines": 2, "path": "02-systems"})
    assert out == "bm_search in main: Mac mini"
    tool, sent = one_call(notes)
    assert tool == "bm_search"
    assert sent == {
        "project": "main",
        "query": "Mac mini",
        "lines": 2,
        "path": "02-systems",
        "max_matches": 10,
        "compact": False,
        "page": 1,
        "page_size": 10,
        "output_format": "text",
    }


async def test_notes_read_and_recent_pin_project_and_command(notes):
    await call(notes, "notes_read", {"identifier": "02-systems/mac-mini.md", "section": "Agents"})
    out = await call(notes, "notes_recent", {"since": "3d"})
    # basic-memory 1.0.0 has no bm_recent: the call falls back to bm_project(command="recent").
    assert out == "bm_project in main: recent"
    assert [t for t, _ in notes.calls] == ["bm_read", "bm_project"]
    assert notes.calls[0][1]["project"] == "main" and notes.calls[0][1]["section"] == "Agents"
    assert notes.calls[1][1] == {
        "project": "main",
        "command": "recent",
        "since": "3d",
        "page": 1,
        "page_size": 10,
        "output_format": "text",
    }


async def test_notes_recent_uses_bm_recent_on_basic_memory_1_1():
    notes = Notes("1.1.0")
    out = await call(notes, "notes_recent", {"since": "24h", "items": ["note"]})
    assert out == "bm_recent in main: "
    tool, sent = one_call(notes)
    assert tool == "bm_recent"
    assert sent == {
        "project": "main",
        "since": "24h",
        "items": ["note"],
        "page": 1,
        "page_size": 10,
        "output_format": "text",
    }  # no `command`: bm_recent has none


@pytest.mark.parametrize("version", ["1.0.0", "1.1.0"])
async def test_every_notes_tool_works_on_both_basic_memory_releases(version):
    notes = Notes(version)
    await call(notes, "notes_search", {"query": "x"})
    await call(notes, "notes_read", {"identifier": "a.md"})
    await call(notes, "notes_list", {})
    await call(notes, "notes_find", {"name": "*.md"})
    await call(notes, "notes_context", {"identifier": "a.md"})
    await call(notes, "notes_recent", {})
    await call(notes, "notes_write", {"content": "x", "identifier": "00-x/a.md"})
    await call(
        notes, "notes_edit", {"identifier": "00-x/a.md", "command": "append", "content": "y"}
    )
    recent = "bm_project" if version == "1.0.0" else "bm_recent"
    assert [t for t, _ in notes.calls] == [
        "bm_search",
        "bm_read",
        "bm_list",
        "bm_find",
        "bm_context",
        recent,
        "bm_write",
        "bm_edit",
    ]
    assert all(sent["project"] == "main" for _, sent in notes.calls)


@pytest.mark.parametrize("tool", ["bm_project_list", "bm_project_create"])
async def test_1_1_project_tools_are_not_reachable(tool):
    notes = Notes("1.1.0")
    with pytest.raises(NotesError, match="isn't available"):
        await notes.bridge.call(tool, {"name": "evil", "path": "/tmp"})
    assert notes.calls == []


@pytest.mark.parametrize("tool", BM_BLOCKED_TOOLS + ("bm_man", "bm_schema", "nope"))
async def test_bridge_refuses_tools_off_the_allowlist(notes, tool):
    with pytest.raises(NotesError, match="isn't available"):
        await notes.bridge.call(tool, {"content": "x", "identifier": "y"})
    assert notes.calls == []  # nothing reached basic-memory


async def test_notes_write_forwards_with_project_pinned(notes):
    out = await call(
        notes,
        "notes_write",
        {"content": "---\ntitle: T\n---\n# T\n", "identifier": "00-x/t.md", "tags": ["a"]},
    )
    assert out == "bm_write in main: 00-x/t.md"
    tool, sent = one_call(notes)
    assert tool == "bm_write"
    assert sent == {
        "project": "main",
        "content": "---\ntitle: T\n---\n# T\n",
        "identifier": "00-x/t.md",
        "note_type": "note",
        "tags": ["a"],
        "output_format": "text",
    }  # overwrite unset -> upstream default
    # a project passed to the bridge itself is replaced, never forwarded
    assert notes.bridge.prepare(
        "bm_write", {"content": "x", "identifier": "y.md", "project": "other", "workspace": "w"}
    ) == {"content": "x", "identifier": "y.md", "project": "main"}


async def test_notes_edit_keeps_its_command_and_pins_project(notes):
    out = await call(
        notes,
        "notes_edit",
        {
            "identifier": "02-systems/mac-mini.md",
            "command": "append",
            "content": "- more\n",
            "expected_checksum": "abc",
        },
    )
    assert out == "bm_edit in main: 02-systems/mac-mini.md"
    tool, sent = one_call(notes)
    assert tool == "bm_edit"
    assert sent == {
        "project": "main",
        "identifier": "02-systems/mac-mini.md",
        "command": "append",
        "content": "- more\n",
        "expected_checksum": "abc",
        "expected_replacements": 1,
        "replace_subsections": True,
        "output_format": "text",
    }
    with pytest.raises(ToolError):  # the edit kind is validated by the schema, not forwarded
        await call(notes, "notes_edit", {"identifier": "x.md", "command": "delete_everything"})
    assert len(notes.calls) == 1


@pytest.mark.parametrize(
    "args",
    [
        {"identifier": "../etc/passwd"},
        {"identifier": "/notes/x.md"},
        {"identifier": "02-systems/../../x.md"},
        {"identifier": "templates/daily.md"},
        {"title": "daily", "directory": "templates"},
        {"title": "x", "directory": "/templates/"},
        {"identifier": "file:///etc/hosts"},
        {"identifier": "%2e%2e/x.md"},
        {"identifier": "02-systems/%2E%2E/%2e%2e/x.md"},
        {"identifier": "memory://../x"},
        {"identifier": "memory:///etc/hosts"},
        {"identifier": "memory://templates/daily"},
        {"identifier": "memory://main/templates/daily"},
        {"identifier": "main/templates/daily.md"},
        {"identifier": " templates/daily.md"},
        {"identifier": "templates%2Fdaily.md"},
        {"identifier": "Templates\\daily.md"},
        {"title": "daily", "directory": " templates "},
        {"title": "daily", "directory": "main/templates"},
        {"title": "../templates/daily", "directory": "03-diary"},
        {"title": "templates/daily"},
        {"title": "templates%2Fdaily", "directory": "."},
        {"title": "templates\\daily", "directory": "main"},
        {"title": "/etc/hosts"},
    ],
)
async def test_writes_stay_inside_the_vault_and_out_of_templates(notes, args):
    with pytest.raises(ToolError, match="vault|templates"):
        await call(notes, "notes_write", {"content": "x", **args})
    if "identifier" in args:
        with pytest.raises(ToolError, match="vault|templates"):
            await call(
                notes,
                "notes_edit",
                {"identifier": args["identifier"], "command": "append", "content": "x"},
            )
    assert notes.calls == []  # refused before anything reached basic-memory
    # reads are not restricted the same way (permalinks, titles, memory:// URLs all work)
    await call(notes, "notes_read", {"identifier": "memory://main/02-systems/mac-mini"})
    assert len(notes.calls) == 1


@pytest.mark.parametrize(
    "identifier",
    ["02-systems/mac-mini.md", "memory://main/02-systems/mac-mini", "main/02-systems/mac-mini"],
)
async def test_ordinary_write_paths_still_pass(notes, identifier):
    await call(notes, "notes_edit", {"identifier": identifier, "command": "append", "content": "x"})
    assert len(notes.calls) == 1


@pytest.mark.parametrize(
    "args",
    [
        {"title": "Templates and how to use them", "directory": "02-systems"},
        {"title": "templates"},
        {"title": "2026-12-26", "directory": "03-diary"},
        {"title": "sub/Mac mini", "directory": "02-systems"},
    ],
)
async def test_ordinary_write_titles_still_pass(notes, args):
    await call(notes, "notes_write", {"content": "x", **args})
    assert len(notes.calls) == 1


@pytest.mark.parametrize(
    ("tool", "args"),
    [
        ("notes_read", {"identifier": "../../etc/passwd"}),
        ("notes_read", {"identifier": "02-systems/%2e%2e/%2e%2e/x"}),
        ("notes_read", {"identifier": "memory://main/../../x"}),
        ("notes_list", {"path": "/../.."}),
        ("notes_find", {"path": "03-diary/..\\..", "name": "*.md"}),
        ("notes_search", {"query": "x", "path": "../"}),
        ("notes_context", {"identifier": "../*"}),
    ],
)
async def test_reads_cannot_climb_out_of_the_vault(notes, tool, args):
    with pytest.raises(ToolError, match="vault"):
        await call(notes, tool, args)
    assert notes.calls == []
    # the notes root, folders, patterns and titles with dots still read
    await call(notes, "notes_list", {"path": "/"})
    await call(notes, "notes_context", {"identifier": "02-systems/*"})
    await call(notes, "notes_read", {"identifier": "Wait... what"})
    assert len(notes.calls) == 3


async def test_bridge_overrides_scope_and_command_arguments(notes):
    sent = notes.bridge.prepare(
        "bm_search",
        {
            "query": "x",
            "project": "other",
            "projects": ["a"],
            "all_projects": True,
            "workspace": "w",
            "page": None,
        },
    )
    assert sent == {"query": "x", "project": "main"}
    sent = notes.bridge.prepare("bm_project", {"command": "create", "name": "evil", "path": "/tmp"})
    assert sent["command"] == "recent" and sent["project"] == "main"
    await notes.bridge.call("bm_project", {"command": "create", "name": "evil"})
    assert one_call(notes)[1]["command"] == "recent"


async def test_delete_and_move_absent_even_though_upstream_has_them(notes):
    async with Client(notes.fake) as c:  # the fake really does offer them
        upstream = {t.name for t in (await c.list_tools()).tools}
    assert upstream >= set(BM_BLOCKED_TOOLS + BM_WRITE_TOOLS)
    names = set(await list_tools(notes))
    assert not {n for n in names if n.startswith("bm_")}  # bm_* names never surface
    assert not {n for n in names if "delete" in n or "move" in n}
    for name in BM_BLOCKED_TOOLS + BM_WRITE_TOOLS:
        with pytest.raises(ToolError, match="Unknown tool|not found|unknown"):
            await call(notes, name, {"project": "main", "content": "x", "identifier": "x.md"})
    assert notes.calls == []


async def test_upstream_tool_error_is_passed_on(notes):
    with pytest.raises(ToolError, match="Note not found"):
        await call(notes, "notes_read", {"identifier": "missing.md"})


async def test_basic_memory_down_is_a_tool_error_and_raw_still_works(notes):
    notes.bridge.target = "http://127.0.0.1:9/mcp"
    notes.bridge.timeout = 3.0
    with pytest.raises(ToolError, match="isn't reachable"):
        await call(notes, "notes_search", {"query": "anything"})
    out = json.loads(await call(notes, "raw_list", {}))
    assert "house-transcripts" in {e["name"] for e in out["entries"]}


async def test_startup_probe(notes):
    notes.bridge.target = "http://127.0.0.1:9/mcp"
    with pytest.raises(NotesError, match="isn't reachable"):
        await notes.bridge.probe()
    # Each release offers every allowed tool except the one its fallback replaces.
    for version, absent in (("1.0.0", {"bm_recent"}), ("1.1.0", {"bm_project"})):
        notes.bridge.target = make_fake_basic_memory([], version)
        assert set(await notes.bridge.probe()) >= set(notes_mod.UPSTREAM_TOOLS) - absent


async def test_no_notes_tools_without_a_bridge():
    bare = MCPServer("bare")
    assert register_notes_tools(bare, None) == []
    assert await bare.list_tools() == []
    names = {t.name for t in await build_server(None).list_tools()}
    assert names == FILE_TOOLS


@pytest.mark.parametrize(
    "kwargs,match",
    [
        ({"target": "basic-memory:8000"}, "http"),
        ({"timeout": 100}, "Cloudflare"),
        ({"project": " "}, "PROJECT"),
    ],
)
def test_notes_config_validation(kwargs, match):
    with pytest.raises(ValueError, match=match):
        NotesBridge(**{"target": "http://basic-memory:8000/mcp", **kwargs})


def test_notes_default_timeout_fits_cloudflare():
    import inspect

    assert inspect.signature(NotesBridge).parameters["timeout"].default <= 30


def test_render_skips_binary_blocks():
    class Img:
        type = "image"

    class Txt:
        type = "text"
        text = "hello"

    assert render([Txt(), Img()]) == "hello\n[image content omitted]"
