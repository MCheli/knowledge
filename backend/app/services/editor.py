"""Saving notes: permissions, optimistic concurrency, templates, and the hand-off to basic-memory.

The vault is read-only for this app. A save goes: check the caller may write the note, check the
file has not changed since the client loaded it (sha256 of the text), ask basic-memory to write
it, wait for the file to land in the vault, reindex. Nothing here opens a vault file for writing.
"""

from __future__ import annotations

import asyncio
import datetime as dt
import hashlib
import logging
import re
from dataclasses import dataclass
from typing import Any

import yaml

from app.config import settings
from app.core.access import Principal
from app.vault.maps import MapNames
from app.vault.parser import Section, parse_note, split_front_matter, wikilink_target

logger = logging.getLogger("knowledge.editor")

TEMPLATES_FOLDER = "templates"
WRITABLE_SUFFIX = ".md"
# Folders nobody edits through the app: templates are copied, never changed here.
READ_ONLY_FOLDERS = frozenset({TEMPLATES_FOLDER})
_PLACEHOLDER_DATE = "YYYY-MM-DD"
_PLACEHOLDER_TITLE = "Note Title"
_PLACEHOLDER_LIST_ITEMS = {"[[Map]]", "type-tag", "Nickname"}
_PLACEHOLDER_BODY_LINES = {"- [category] fact", "- related_to [[Target]]"}
_TEMPLATE_IDENTITY_KEYS = {"permalink"}
_SAFE_SEGMENT_RE = re.compile(r"^[^/\\\x00]+$")


class EditorError(Exception):
    """A save the app itself refuses (before basic-memory is involved)."""

    def __init__(self, status: int, code: str, message: str, **extra: Any) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message
        self.extra = extra


@dataclass(frozen=True)
class RawNote:
    path: str
    text: str
    hash: str
    front_matter: dict[str, Any]
    front_matter_text: str | None  # the YAML between the fences, verbatim
    body: str
    front_matter_error: str | None

    def as_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "text": self.text,
            "hash": self.hash,
            "front_matter": self.front_matter,
            "body": self.body,
            "front_matter_error": self.front_matter_error,
        }


def content_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Paths
# ---------------------------------------------------------------------------


def normalise_path(path: str) -> str:
    """A vault-relative posix path with the .md extension, or raise 422."""
    clean = path.strip().replace("\\", "/").strip("/")
    if not clean:
        raise EditorError(422, "invalid_path", "Empty note path")
    parts = clean.split("/")
    for part in parts:
        if part in ("", ".", "..") or part.startswith(".") or not _SAFE_SEGMENT_RE.match(part):
            raise EditorError(422, "invalid_path", f"Invalid note path: {path}")
    if not clean.endswith(WRITABLE_SUFFIX):
        clean += WRITABLE_SUFFIX
    return clean


def vault_file(path: str):
    file = settings.vault_path / path
    if not file.resolve().is_relative_to(settings.vault_path):
        raise EditorError(422, "invalid_path", f"Invalid note path: {path}")
    return file


def folder_of(path: str) -> str:
    return path.split("/")[0] if "/" in path else ""


# ---------------------------------------------------------------------------
# Reading the raw note
# ---------------------------------------------------------------------------


def raw_from_text(path: str, text: str) -> RawNote:
    fm, body, body_start, error = split_front_matter(text)
    fm_text = None
    if body_start:
        lines = text.split("\n")
        fm_text = "\n".join(lines[1 : body_start - 1])
    return RawNote(
        path=path,
        text=text,
        hash=content_hash(text),
        front_matter=fm,
        front_matter_text=fm_text,
        body=body,
        front_matter_error=error,
    )


def read_raw(path: str) -> RawNote | None:
    """The note as it is on disk right now, or None when it does not exist."""
    file = vault_file(path)
    try:
        text = file.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except UnicodeDecodeError:
        text = file.read_text(encoding="utf-8", errors="replace")
    return raw_from_text(path, text)


# ---------------------------------------------------------------------------
# Permissions
# ---------------------------------------------------------------------------


def can_write(principal: Principal, path: str, maps: list[str] | None = None) -> bool:
    """Owner: any note. Editor: notes their grants cover. Viewers and API keys: never."""
    if principal.kind != "session":
        return False
    if folder_of(path) in READ_ONLY_FOLDERS:
        return False
    role = principal.user.role
    if role == "owner":
        return True
    if role != "editor":
        return False
    from app.index.db import reader

    with reader() as conn:
        names = MapNames.load(conn)
    return principal.scope.allows(path, maps or [], names)


def require_write(principal: Principal, path: str, maps: list[str] | None = None) -> None:
    if principal.kind != "session":
        raise EditorError(403, "forbidden", "API keys cannot edit notes")
    if principal.user.role not in ("owner", "editor"):
        raise EditorError(403, "forbidden", "Only the owner and editors can edit notes")
    if not can_write(principal, path, maps):
        raise EditorError(403, "forbidden", "Your grants do not cover this note")


def check_base_hash(current: RawNote | None, base_hash: str | None) -> None:
    """Optimistic concurrency: the client says which revision it edited."""
    if base_hash is None:
        return
    if current is None:
        raise EditorError(409, "conflict", "The note was deleted since you loaded it", current=None)
    if current.hash != base_hash:
        raise EditorError(
            409, "conflict", "The note changed since you loaded it", current=current.as_dict()
        )


# ---------------------------------------------------------------------------
# Composing the file text
# ---------------------------------------------------------------------------


class _Dumper(yaml.SafeDumper):
    pass


def _str_presenter(dumper: yaml.SafeDumper, data: str):
    if "\n" in data:
        return dumper.represent_scalar("tag:yaml.org,2002:str", data, style="|")
    return dumper.represent_scalar("tag:yaml.org,2002:str", data)


_Dumper.add_representer(str, _str_presenter)


def dump_front_matter(front_matter: dict[str, Any]) -> str:
    """YAML for the fences, keys in the given order, lists as block sequences."""
    if not front_matter:
        return ""
    text = yaml.dump(
        front_matter,
        Dumper=_Dumper,
        sort_keys=False,
        allow_unicode=True,
        default_flow_style=False,
        width=1000,
    )
    return text.rstrip("\n")


def compose(front_matter: dict[str, Any], body: str, original: RawNote | None = None) -> str:
    """Front matter + body as one file. Unchanged front matter keeps its original YAML text."""
    if original is not None and original.front_matter_text is not None:
        if front_matter == original.front_matter and not original.front_matter_error:
            fm_text = original.front_matter_text
        else:
            fm_text = dump_front_matter(front_matter)
    else:
        fm_text = dump_front_matter(front_matter)
    body = body.replace("\r\n", "\n")
    if body and not body.endswith("\n"):
        body += "\n"
    if not fm_text and not front_matter:
        return body
    head = f"---\n{fm_text}\n---\n" if fm_text else "---\n---\n"
    if body and not body.startswith("\n"):
        head += "\n"
    return head + body


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------


def _options(value: str) -> list[str] | None:
    """'a | b | c' -> ['a', 'b', 'c']; None for ordinary strings."""
    if " | " not in value:
        return None
    opts = [o.strip() for o in value.split("|")]
    return [o for o in opts if o] or None


@dataclass(frozen=True)
class Template:
    path: str
    name: str  # basename without .md, e.g. "knowledge"
    text: str
    types: tuple[str, ...]  # the type options the template lists, if any

    def as_dict(self) -> dict[str, Any]:
        return {"path": self.path, "name": self.name, "types": list(self.types)}


def list_templates() -> list[Template]:
    folder = settings.vault_path / TEMPLATES_FOLDER
    if not folder.is_dir():
        return []
    out = []
    for file in sorted(folder.glob("*.md")):
        if file.name.startswith("."):
            continue
        try:
            text = file.read_text(encoding="utf-8")
        except OSError:
            continue
        fm, _, _, _ = split_front_matter(text)
        types: tuple[str, ...] = ()
        fm_type = fm.get("type")
        if isinstance(fm_type, str):
            types = tuple(_options(fm_type) or ([fm_type.strip()] if fm_type.strip() else []))
        out.append(Template(f"{TEMPLATES_FOLDER}/{file.name}", file.stem, text, types))
    return out


def template_for(folder: str, note_type: str | None) -> Template | None:
    """The template that fits: named after the folder, named after the type, or listing it."""
    templates = list_templates()
    for t in templates:
        if t.name.lower() == folder.lower():
            return t
    if note_type:
        for t in templates:
            if t.name.lower() == note_type.lower():
                return t
        for t in templates:
            if note_type.lower() in (x.lower() for x in t.types):
                return t
    return None


def fill_template(
    template: Template | None,
    *,
    title: str,
    note_type: str | None,
    maps: list[str] | None = None,
    extra: dict[str, Any] | None = None,
    body: str | None = None,
    today: str | None = None,
) -> tuple[dict[str, Any], str]:
    """Front matter and body for a new note from a template (or a bare default)."""
    today = today or dt.date.today().isoformat()
    maps = [wikilink_target(m) for m in (maps or []) if str(m).strip()]
    if template is None:
        fm: dict[str, Any] = {"title": title}
        if note_type:
            fm["type"] = note_type
        if maps:
            fm["categories"] = [f"[[{m}]]" for m in maps]
        fm["updated"] = today
        fm.update(extra or {})
        text = body if body is not None else f"# {title}\n\n"
        return fm, text

    tpl_fm, tpl_body, _, _ = split_front_matter(template.text)
    fm = {}
    for key, value in tpl_fm.items():
        # basic-memory stamps its own permalink on every synced file, the template included;
        # a new note must not inherit the template's identity.
        if key in _TEMPLATE_IDENTITY_KEYS:
            continue
        if isinstance(value, str):
            opts = _options(value)
            if key == "title":
                fm[key] = title
            elif key == "type":
                fm[key] = note_type or (opts[0] if opts else value)
            elif opts:
                fm[key] = opts[0]
            elif value.strip() == _PLACEHOLDER_DATE:
                fm[key] = today
            else:
                fm[key] = value
        elif isinstance(value, list):
            items = [v for v in value if not (isinstance(v, str) and v in _PLACEHOLDER_LIST_ITEMS)]
            if key == "categories":
                items = [f"[[{m}]]" for m in maps] or items
            elif key == "tags" and not items and note_type:
                items = [note_type]
            fm[key] = items
        else:
            fm[key] = value
    if "title" not in fm:
        fm = {"title": title, **fm}
    if note_type and fm.get("type") in (None, ""):
        fm["type"] = note_type
    fm.update(extra or {})

    if body is not None:
        text = body
    else:
        lines = []
        for line in tpl_body.split("\n"):
            if line.strip() in _PLACEHOLDER_BODY_LINES:
                continue
            lines.append(line.replace(_PLACEHOLDER_TITLE, title))
        text = "\n".join(lines).lstrip("\n")
    return fm, text


# ---------------------------------------------------------------------------
# Sections (for appending)
# ---------------------------------------------------------------------------


def find_section(body: str, heading: str) -> Section | None:
    note = parse_note("x.md", body)
    wanted = heading.strip().lstrip("#").strip().lower()
    for s in note.sections:
        if s.heading is not None and s.heading.strip().lower() == wanted:
            return s
    return None


def section_body_without_subsections(section: Section) -> list[str]:
    """The section's own lines (after its heading) up to its first sub-heading."""
    out: list[str] = []
    for line in section.lines[1:]:
        m = re.match(r"^(#{1,6})\s+\S", line)
        if m and len(m.group(1)) > section.level:
            break
        out.append(line)
    return out


def appended_section_body(section: Section, content: str) -> str:
    """The section's content with `content` appended, as replace_section wants it (no heading)."""
    existing = section_body_without_subsections(section)
    while existing and not existing[-1].strip():
        existing.pop()
    while existing and not existing[0].strip():
        existing.pop(0)
    new_lines = content.replace("\r\n", "\n").strip("\n").split("\n")
    return "\n".join([*existing, *new_lines])


# ---------------------------------------------------------------------------
# Waiting for basic-memory's write to land in the vault
# ---------------------------------------------------------------------------


async def wait_for_file(path: str, *, previous_hash: str | None, timeout: float | None = None):
    """Poll until the file exists with a different hash (or any hash when it was absent).

    basic-memory accepts a write and materialises the Markdown file shortly after. Returns the
    RawNote as it is on disk (or None when nothing appeared) and whether it changed in time.
    """
    timeout = settings.SAVE_SETTLE_SECONDS if timeout is None else timeout
    loop = asyncio.get_running_loop()
    deadline = loop.time() + timeout
    seen: RawNote | None = None
    while True:
        current = await asyncio.to_thread(read_raw, path)
        if current is not None and current.hash != previous_hash:
            # Give a partially written file a moment to settle.
            await asyncio.sleep(0.05)
            again = await asyncio.to_thread(read_raw, path)
            if again is not None and again.hash == current.hash:
                return again, True
            seen = again or current
        else:
            seen = current
        if loop.time() >= deadline:
            return seen, False
        await asyncio.sleep(0.1)
