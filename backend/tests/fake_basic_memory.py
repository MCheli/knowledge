"""A fake basic-memory MCP server for tests.

It speaks real MCP over streamable HTTP (the `mcp` package's MCPServer + uvicorn in a thread) and
implements the three tools the app uses, `bm_write`, `bm_edit` and `bm_read`, with the semantics
that matter to the app (basic_memory 1.0.0, basic_memory/mcp/tools/{write,edit,read}.py):

- every call needs `project`; `output_format="json"` returns a JSON object;
- refusals are tool errors whose text is `{"error": CODE, "message": ...}`;
- bm_write refuses an existing path without `overwrite`; a written note gets a `permalink`
  added to its front matter and the front matter is re-serialised, as basic-memory does;
- the file is written a moment *after* the tool answers (basic-memory accepts a write and
  materialises the Markdown file asynchronously), so the app has to wait for it;
- bm_edit supports append, prepend, replace_section (with replace_subsections),
  insert_after_section and set_metadata, and refuses a missing note.

Every call is recorded in `calls` so tests can assert what the app asked for.
"""

from __future__ import annotations

import hashlib
import json
import re
import threading
import time
from pathlib import Path
from typing import Any

import uvicorn
import yaml
from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def _refuse(code: str, message: str, try_instead: str | None = None) -> ToolError:
    payload: dict[str, str] = {"error": code, "message": message}
    if try_instead:
        payload["try_instead"] = try_instead
    return ToolError(json.dumps(payload))


def _split(text: str) -> tuple[dict[str, Any], str]:
    lines = text.split("\n")
    if lines and lines[0].strip() == "---":
        for i in range(1, len(lines)):
            if lines[i].strip() == "---":
                data = yaml.safe_load("\n".join(lines[1:i])) or {}
                return (data if isinstance(data, dict) else {}), "\n".join(lines[i + 1 :])
    return {}, text


def _join(fm: dict[str, Any], body: str) -> str:
    dumped = yaml.safe_dump(fm, sort_keys=False, allow_unicode=True, default_flow_style=False)
    body = body.lstrip("\n")
    return f"---\n{dumped}---\n\n{body}"


def _permalink(path: str) -> str:
    stem = path[:-3] if path.endswith(".md") else path
    return re.sub(r"[^a-z0-9/]+", "-", stem.lower()).strip("-")


def _checksum(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _sections(lines: list[str]) -> list[tuple[int, str, int]]:
    """[(level, heading, line index)] for every ATX heading outside code fences."""
    out = []
    fence = False
    for i, line in enumerate(lines):
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
            continue
        if fence:
            continue
        m = HEADING_RE.match(line)
        if m:
            out.append((len(m.group(1)), m.group(2).strip(), i))
    return out


class FakeBasicMemory:
    def __init__(self, vault: Path, project: str, *, write_delay: float = 0.15) -> None:
        self.vault = vault
        self.project = project
        self.write_delay = write_delay
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.server = MCPServer(name="Basic Memory (fake)")
        self._register()
        self._uvicorn: uvicorn.Server | None = None
        self._thread: threading.Thread | None = None

    # --- helpers -------------------------------------------------------------

    def _check_project(self, project: str) -> None:
        if project != self.project:
            raise _refuse("NOT_FOUND", f"Project '{project}' not found.")

    def _file(self, identifier: str) -> Path:
        rel = identifier.strip("/")
        if not rel.endswith(".md"):
            rel += ".md"
        return self.vault / rel

    def _write_later(self, file: Path, text: str) -> None:
        def run() -> None:
            time.sleep(self.write_delay)
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_text(text, encoding="utf-8")

        threading.Thread(target=run, daemon=True).start()

    def _canonical(self, path: str, text: str) -> str:
        fm, body = _split(text)
        fm.setdefault("permalink", _permalink(path))
        return _join(fm, body)

    def _change(self, action: str, path: str, text: str) -> dict[str, Any]:
        fm, _ = _split(text)
        return {
            "action": action,
            "title": str(fm.get("title") or Path(path).stem),
            "permalink": fm.get("permalink"),
            "file_path": path,
            "checksum": _checksum(text),
        }

    # --- tools ----------------------------------------------------------------

    def _register(self) -> None:
        fake = self

        @self.server.tool(name="bm_write")
        def bm_write(
            content: str,
            project: str,
            identifier: str | None = None,
            title: str | None = None,
            directory: str | None = None,
            overwrite: bool | None = None,
            expected_checksum: str | None = None,
            output_format: str = "text",
        ) -> str:
            fake.calls.append(("bm_write", {"identifier": identifier, "overwrite": overwrite}))
            fake._check_project(project)
            if identifier is None:
                if not title or directory is None:
                    raise _refuse("INVALID_ARGUMENTS", "Say where the note goes.")
                identifier = f"{directory.strip('/')}/{title}.md"
            file = fake._file(identifier)
            rel = file.relative_to(fake.vault).as_posix()
            if file.exists() and not overwrite and expected_checksum is None:
                raise _refuse(
                    "ALREADY_EXISTS",
                    f"A note already exists at '{rel}'. Nothing was written.",
                    "bm_edit(...) to add to it, or bm_write(..., overwrite=true) to replace it",
                )
            text = fake._canonical(rel, content)
            fake._write_later(file, text)
            result = fake._change("updated" if file.exists() else "created", rel, text)
            result["similar_notes"] = []
            return json.dumps(result) if output_format == "json" else f"Created {rel}"

        @self.server.tool(name="bm_edit")
        def bm_edit(
            identifier: str,
            command: str,
            project: str,
            content: str | None = None,
            section: str | None = None,
            find_text: str | None = None,
            expected_replacements: int = 1,
            replace_subsections: bool = True,
            metadata: dict[str, Any] | None = None,
            expected_checksum: str | None = None,
            output_format: str = "text",
        ) -> str:
            fake.calls.append(
                ("bm_edit", {"identifier": identifier, "command": command, "section": section})
            )
            fake._check_project(project)
            file = fake._file(identifier)
            rel = file.relative_to(fake.vault).as_posix()
            if not file.exists():
                raise _refuse("NOT_FOUND", f"Note not found: '{identifier}'. Nothing was changed.")
            current = file.read_text(encoding="utf-8")
            fm, body = _split(current)
            if command == "append":
                body = body.rstrip("\n") + "\n" + (content or "") + "\n"
            elif command == "prepend":
                body = (content or "") + "\n\n" + body.lstrip("\n")
            elif command in ("replace_section", "insert_after_section", "insert_before_section"):
                if not section:
                    raise _refuse("INVALID_ARGUMENTS", f"{command} needs `section`.")
                lines = body.split("\n")
                heads = _sections(lines)
                wanted = section.strip().lstrip("#").strip().lower()
                hits = [h for h in heads if h[1].lower() == wanted]
                if not hits:
                    raise _refuse("NOT_FOUND", f"Section '{section}' not found in '{rel}'.")
                if len(hits) > 1:
                    raise _refuse("AMBIGUOUS", f"Section '{section}' appears {len(hits)} times.")
                level, _, start = hits[0]
                end = len(lines)
                for lvl, _, idx in heads:
                    if idx > start and (lvl <= level or not replace_subsections):
                        end = idx
                        break
                new = (content or "").strip("\n").split("\n")
                if command == "replace_section":
                    lines[start + 1 : end] = ["", *new, ""]
                elif command == "insert_after_section":
                    lines[start + 1 : start + 1] = ["", *new]
                else:
                    lines[start:start] = [*new, ""]
                body = "\n".join(lines)
            elif command == "find_replace":
                if not find_text or current.count(find_text) != expected_replacements:
                    raise _refuse("INVALID_ARGUMENTS", "find_text count mismatch")
                body = body.replace(find_text, content or "")
            elif command == "set_metadata":
                if not metadata:
                    raise _refuse("INVALID_ARGUMENTS", "set_metadata needs `metadata`.")
            else:
                raise _refuse("INVALID_ARGUMENTS", f"Unsupported command {command}")
            if metadata:
                for key in ("title", "permalink"):
                    if key in metadata:
                        raise _refuse("INVALID_ARGUMENTS", f"metadata cannot change {key}")
                fm.update(metadata)
            fm.setdefault("permalink", _permalink(rel))
            text = _join(fm, body)
            fake._write_later(file, text)
            result = fake._change("edited", rel, text)
            result["command"] = command
            return json.dumps(result) if output_format == "json" else f"Edited {rel}"

        @self.server.tool(name="bm_read")
        def bm_read(
            identifier: str,
            project: str,
            include_content: bool = True,
            include_frontmatter: bool = True,
            output_format: str = "text",
        ) -> str:
            fake.calls.append(("bm_read", {"identifier": identifier}))
            fake._check_project(project)
            file = fake._file(identifier)
            if not file.exists():
                raise _refuse("NOT_FOUND", f"Note not found: '{identifier}'.")
            text = file.read_text(encoding="utf-8")
            rel = file.relative_to(fake.vault).as_posix()
            fm, _ = _split(text)
            meta = {
                "title": fm.get("title") or file.stem,
                "permalink": fm.get("permalink"),
                "file_path": rel,
                "checksum": _checksum(text),
                "updated_at": "2026-01-01T00:00:00",
            }
            if include_content:
                meta["content"] = text
            return json.dumps(meta) if output_format == "json" else text

    # --- lifecycle --------------------------------------------------------------

    def start(self, port: int) -> None:
        app = self.server.streamable_http_app(streamable_http_path="/mcp", stateless_http=True)
        config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
        self._uvicorn = uvicorn.Server(config)
        self._thread = threading.Thread(target=self._uvicorn.run, daemon=True)
        self._thread.start()
        deadline = time.time() + 10
        while not self._uvicorn.started:
            if time.time() > deadline:
                raise RuntimeError("fake basic-memory did not start")
            time.sleep(0.02)

    def stop(self) -> None:
        if self._uvicorn is not None:
            self._uvicorn.should_exit = True
        if self._thread is not None:
            self._thread.join(timeout=5)
