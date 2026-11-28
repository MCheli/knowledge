"""The basic-memory MCP client: the only way this app changes a note.

basic-memory (https://github.com/basicmachines-co/basic-memory) owns the vault. The app mounts
the vault read-only and asks basic-memory to write through its MCP server (streamable HTTP),
using the official `mcp` Python client. Three tools are used:

- `bm_write`  create a note at a path, or replace one (`overwrite=true`)
- `bm_edit`   change part of a note: `append`, `replace_section`, `set_metadata`, ...
- `bm_read`   metadata only (`include_content=false`), to confirm a note exists

Every tool is called with `output_format="json"` and the configured `project`. A refusal comes
back as a tool error whose text is JSON (`{"error": CODE, "message": ...}`); it is raised here
as `BasicMemoryError` with that code so the API can map it to an HTTP status.
"""

from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from typing import Any

from app.config import settings

logger = logging.getLogger("knowledge.basic_memory")

# basic-memory's refusal codes (basic_memory/mcp/refusals.py) plus our own.
NOT_FOUND = "NOT_FOUND"
ALREADY_EXISTS = "ALREADY_EXISTS"
REVISION_CONFLICT = "REVISION_CONFLICT"
INVALID_ARGUMENTS = "INVALID_ARGUMENTS"
UNSUPPORTED = "UNSUPPORTED"
LOCKED = "LOCKED"
UNAVAILABLE = "UNAVAILABLE"
OUTCOME_UNKNOWN = "OUTCOME_UNKNOWN"
NOT_CONFIGURED = "NOT_CONFIGURED"

_CODE_PREFIX_RE = re.compile(r"^([A-Z_]{4,}):\s*(.*)$", re.S)


class BasicMemoryError(Exception):
    """A tool call basic-memory refused, or one that never got an answer."""

    def __init__(self, code: str, message: str, *, try_instead: str | None = None) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.try_instead = try_instead


@dataclass(frozen=True)
class NoteChange:
    """What bm_write / bm_edit report: where the note is now and basic-memory's checksum."""

    action: str
    file_path: str
    title: str | None
    permalink: str | None
    checksum: str | None

    @classmethod
    def from_json(cls, data: dict[str, Any]) -> NoteChange:
        return cls(
            action=str(data.get("action") or ""),
            file_path=str(data.get("file_path") or ""),
            title=data.get("title"),
            permalink=data.get("permalink"),
            checksum=data.get("checksum"),
        )


def parse_tool_error(text: str) -> BasicMemoryError:
    """Turn a tool error's text into a BasicMemoryError.

    With output_format=json the text is `{"error": CODE, "message": ..., "try_instead": ...}`;
    argument-validation failures and plain refusals are `CODE: message` or free text.
    """
    text = (text or "").strip()
    start = text.find("{")
    if start != -1:
        try:
            data = json.loads(text[start:])
        except json.JSONDecodeError:
            data = None
        if isinstance(data, dict) and data.get("error"):
            return BasicMemoryError(
                str(data["error"]),
                str(data.get("message") or ""),
                try_instead=data.get("try_instead"),
            )
    m = _CODE_PREFIX_RE.match(text)
    if m:
        return BasicMemoryError(m.group(1), m.group(2).strip())
    if "validation error" in text.lower() or "invalid" in text.lower():
        return BasicMemoryError(INVALID_ARGUMENTS, text)
    return BasicMemoryError(OUTCOME_UNKNOWN, text or "basic-memory returned an error")


def parse_tool_result(text: str) -> dict[str, Any]:
    """The JSON object a successful json-format call returns (or {"text": ...} if not JSON)."""
    text = (text or "").strip()
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {"text": text}
    return data if isinstance(data, dict) else {"value": data}


def result_payload(structured: Any, text: str) -> dict[str, Any]:
    """Prefer a real structured object; a server that wraps a string as {"result": "..."}
    (the MCP SDK's convention for primitive returns) is unwrapped to that text."""
    if isinstance(structured, dict) and structured:
        if set(structured) == {"result"}:
            inner = structured["result"]
            if isinstance(inner, dict):
                return inner  # basic-memory 1.0.0 wraps bm_write/bm_edit results this way
            if isinstance(inner, str):
                return parse_tool_result(inner)
        return structured
    return parse_tool_result(text)


class BasicMemoryClient:
    """One MCP session per call: connect, call the tool, disconnect.

    Saves are rare and the server is on the same Docker network, so the handshake cost does not
    matter and there is no long-lived connection to keep healthy.
    """

    def __init__(
        self,
        url: str | None = None,
        project: str | None = None,
        timeout: float | None = None,
    ) -> None:
        self.url = url if url is not None else settings.BASIC_MEMORY_URL
        self.project = project or settings.BASIC_MEMORY_PROJECT
        self.timeout = timeout or settings.BASIC_MEMORY_TIMEOUT_SECONDS

    @property
    def configured(self) -> bool:
        return bool(self.url)

    async def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Call one tool with the project and json output; raise BasicMemoryError on refusal."""
        if not self.url:
            raise BasicMemoryError(
                NOT_CONFIGURED, "Editing is off: KNOWLEDGE_BASIC_MEMORY_URL is not set."
            )
        from mcp import Client

        args = {"project": self.project, "output_format": "json", **arguments}
        try:
            async with Client(self.url, read_timeout_seconds=self.timeout, cache=None) as client:
                result = await client.call_tool(tool, args)
        except BasicMemoryError:
            raise
        except Exception as exc:  # noqa: BLE001 - transport, handshake and protocol errors
            logger.warning(
                "basic-memory %s failed before answering: %s: %s", tool, type(exc).__name__, exc
            )
            raise BasicMemoryError(
                UNAVAILABLE, f"basic-memory did not answer ({type(exc).__name__}: {exc})"
            ) from exc
        text = "".join(getattr(block, "text", "") for block in result.content)
        if result.is_error:
            error = parse_tool_error(text)
            logger.info("basic-memory %s refused: %s", tool, error)
            raise error
        return result_payload(result.structured_content, text)

    async def list_tool_names(self) -> list[str]:
        if not self.url:
            raise BasicMemoryError(NOT_CONFIGURED, "KNOWLEDGE_BASIC_MEMORY_URL is not set.")
        from mcp import Client

        try:
            async with Client(self.url, read_timeout_seconds=self.timeout, cache=None) as client:
                tools = await client.list_tools()
        except Exception as exc:  # noqa: BLE001
            raise BasicMemoryError(UNAVAILABLE, f"basic-memory did not answer: {exc}") from exc
        return sorted(t.name for t in tools.tools)

    # --- the three tools the editor uses --------------------------------------------------

    async def write_note(self, path: str, content: str, *, overwrite: bool) -> NoteChange:
        """bm_write at an exact vault path. overwrite=False refuses an existing note."""
        data = await self.call(
            "bm_write", {"identifier": path, "content": content, "overwrite": overwrite}
        )
        return NoteChange.from_json(data)

    async def edit_note(
        self,
        path: str,
        command: str,
        *,
        content: str | None = None,
        section: str | None = None,
        metadata: dict[str, Any] | None = None,
        replace_subsections: bool = True,
    ) -> NoteChange:
        """bm_edit one existing note."""
        args: dict[str, Any] = {"identifier": path, "command": command}
        if content is not None:
            args["content"] = content
        if section is not None:
            args["section"] = section
        if metadata:
            args["metadata"] = metadata
        if command == "replace_section":
            args["replace_subsections"] = replace_subsections
        data = await self.call("bm_edit", args)
        return NoteChange.from_json(data)

    async def read_meta(self, path: str) -> dict[str, Any]:
        """bm_read without content: title, paths, checksum, updated_at."""
        return await self.call("bm_read", {"identifier": path, "include_content": False})


def client() -> BasicMemoryClient:
    if settings.DEMO_MODE:  # the public demo writes into its own sandbox vault (app/demo.py)
        from app.demo import SandboxWriter

        return SandboxWriter()  # type: ignore[return-value]
    return BasicMemoryClient()
