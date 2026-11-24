"""Render note Markdown to sanitised HTML with in-app wikilinks, callouts and task lists.

The note page shows Observations, Relations and Diary as structured data, so `render_segments`
drops those sections and splits the rest into HTML segments around Bases blocks, which the
frontend renders natively.
"""

from __future__ import annotations

import posixpath
import re
from collections.abc import Callable
from typing import Any

import nh3
from markdown_it import MarkdownIt
from markdown_it.rules_core import StateCore
from markdown_it.rules_inline import StateInline
from markdown_it.token import Token
from mdit_py_plugins.tasklists import tasklists_plugin

from app.vault.parser import (
    DIARY_DAY_RE,
    FENCE_RE,
    WIKILINK_RE,
    ParsedNote,
    Section,
)

Resolver = Callable[[str], str | None]

STRUCTURED_SECTIONS = {"observations", "relations", "diary"}
CALLOUT_RE = re.compile(r"^\[!([A-Za-z0-9_-]+)\]([+-]?)[ \t]*(.*)$")


def note_href(path: str) -> str:
    m = DIARY_DAY_RE.match(path)
    if m:
        return f"/diary/{m.group(3)}"
    return "/notes/" + path


# ---------------------------------------------------------------------------
# markdown-it plugins
# ---------------------------------------------------------------------------


def _wikilink_rule(state: StateInline, silent: bool) -> bool:
    src = state.src
    pos = state.pos
    if src[pos : pos + 2] != "[[":
        return False
    m = WIKILINK_RE.match(src, pos)
    if not m:
        return False
    if not silent:
        target = m.group(1).strip()
        alias = m.group(2).strip() if m.group(2) is not None else None
        token = state.push("wikilink", "", 0)
        token.content = alias or target
        token.meta = {"target": target, "alias": alias}
    state.pos = m.end()
    return True


def _render_wikilink(self, tokens, idx, options, env) -> str:
    token = tokens[idx]
    resolve: Resolver | None = env.get("resolve")
    target = token.meta["target"]
    text = _escape(token.content)
    path = resolve(target) if resolve else None
    if path:
        return (
            f'<a class="wikilink" href="{_escape(note_href(path))}" '
            f'data-note="{_escape(path)}">{text}</a>'
        )
    return f'<span class="wikilink-unresolved" title="No note for {_escape(target)}">{text}</span>'


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


def _callouts_rule(state: StateCore) -> None:
    """Obsidian callouts: a blockquote whose first line is `[!type] Title`."""
    tokens = state.tokens
    i = 0
    while i < len(tokens):
        t = tokens[i]
        if (
            t.type == "blockquote_open"
            and i + 2 < len(tokens)
            and tokens[i + 1].type == "paragraph_open"
            and tokens[i + 2].type == "inline"
        ):
            inline = tokens[i + 2]
            first, _, rest = inline.content.partition("\n")
            m = CALLOUT_RE.match(first.strip())
            if m:
                kind = m.group(1).lower()
                title = m.group(3).strip() or kind.capitalize()
                t.attrJoin("class", f"callout callout-{kind}")
                t.attrSet("data-callout", kind)
                title_open = Token("paragraph_open", "p", 1)
                title_open.attrSet("class", "callout-title")
                title_inline = Token("inline", "", 0)
                title_inline.content = title
                title_inline.children = []
                title_close = Token("paragraph_close", "p", -1)
                if rest.strip():
                    inline.content = rest
                    tokens[i + 1 : i + 1] = [title_open, title_inline, title_close]
                    i += 3
                else:
                    tokens[i + 1 : i + 4] = [title_open, title_inline, title_close]
        i += 1


def _relative_links_rule(state: StateCore) -> None:
    """Turn relative `[text](file.md)` links into in-app links when the target exists."""
    env = state.env
    base_dir: str = env.get("note_dir", "")
    resolve_path: Resolver | None = env.get("resolve_path")
    if resolve_path is None:
        return
    for token in state.tokens:
        if token.type != "inline" or not token.children:
            continue
        for child in token.children:
            if child.type != "link_open":
                continue
            href = child.attrGet("href") or ""
            if "://" in href or href.startswith(("/", "#", "mailto:")):
                continue
            target = href.split("#")[0]
            if not target.endswith(".md"):
                continue
            candidate = posixpath.normpath(posixpath.join(base_dir, target)).lstrip("./")
            path = resolve_path(candidate)
            if path:
                child.attrSet("href", note_href(path))
                child.attrSet("data-note", path)
                child.attrJoin("class", "wikilink")


def build_markdown() -> MarkdownIt:
    md = MarkdownIt("gfm-like", {"html": True, "linkify": True, "typographer": False})
    md.use(tasklists_plugin, enabled=False)
    md.inline.ruler.before("link", "wikilink", _wikilink_rule)
    md.add_render_rule("wikilink", _render_wikilink)
    md.core.ruler.after("block", "callouts", _callouts_rule)
    md.core.ruler.after("inline", "relative_links", _relative_links_rule)
    return md


_MD: MarkdownIt | None = None


def markdown() -> MarkdownIt:
    global _MD
    if _MD is None:
        _MD = build_markdown()
    return _MD


# ---------------------------------------------------------------------------
# Sanitising
# ---------------------------------------------------------------------------

_ALLOWED_TAGS = set(nh3.ALLOWED_TAGS) | {"input"}
_ALLOWED_ATTRS: dict[str, set[str]] = {k: set(v) for k, v in nh3.ALLOWED_ATTRIBUTES.items()}
_ALLOWED_ATTRS["*"] = {"class", "title"}
_ALLOWED_ATTRS["a"] = {"href", "title", "class", "data-note"}
_ALLOWED_ATTRS["input"] = {"checked", "disabled"}  # `type` is restricted to checkbox below
_ALLOWED_ATTRS["blockquote"] = {"cite", "class", "data-callout"}
_ALLOWED_ATTRS["code"] = {"class"}
_ALLOWED_ATTRS["img"] = {"alt", "src", "width", "height"}


def sanitize(html: str) -> str:
    return nh3.clean(
        html,
        tags=_ALLOWED_TAGS,
        attributes=_ALLOWED_ATTRS,
        url_schemes={"http", "https", "mailto"},
        link_rel="noopener noreferrer",
        tag_attribute_values={"input": {"type": {"checkbox"}}},
        set_tag_attribute_values={"input": {"disabled": ""}},
    )


# ---------------------------------------------------------------------------
# Rendering a note
# ---------------------------------------------------------------------------


def render_markdown(
    text: str,
    *,
    resolve: Resolver | None = None,
    resolve_path: Resolver | None = None,
    note_dir: str = "",
) -> str:
    env: dict[str, Any] = {
        "resolve": resolve,
        "resolve_path": resolve_path,
        "note_dir": note_dir,
    }
    return sanitize(markdown().render(text, env))


def _split_on_bases(lines: list[str]) -> list[tuple[str, str]]:
    """Split lines into [('md', text) | ('base', yaml)] chunks in document order."""
    chunks: list[tuple[str, str]] = []
    buf: list[str] = []
    fence: str | None = None
    fence_info = ""
    fence_buf: list[str] = []
    for line in lines:
        if fence is not None:
            m = FENCE_RE.match(line)
            if m and m.group(2)[0] == fence[0] and len(m.group(2)) >= len(fence):
                if fence_info == "base":
                    if buf:
                        chunks.append(("md", "\n".join(buf)))
                        buf = []
                    chunks.append(("base", "\n".join(fence_buf)))
                else:
                    buf.extend(fence_buf)
                    buf.append(line)
                fence = None
                fence_buf = []
            else:
                fence_buf.append(line)
            continue
        m = FENCE_RE.match(line)
        if m:
            fence = m.group(2)
            fence_info = m.group(3).lower()
            fence_buf = []
            if fence_info != "base":
                buf.append(line)
            continue
        buf.append(line)
    if fence is not None and fence_info != "base":
        buf.extend(fence_buf)
    if buf:
        chunks.append(("md", "\n".join(buf)))
    return chunks


def _drop_title_heading(section: Section, title: str) -> list[str]:
    """The first H1 repeats the title; the page shows the title itself."""
    lines = list(section.lines)
    if section.heading is not None and section.level == 1:
        return lines[1:]
    return lines


def render_segments(
    note: ParsedNote,
    *,
    resolve: Resolver | None,
    resolve_path: Resolver | None,
    drop_structured: bool = True,
) -> list[dict[str, Any]]:
    """Render the body as ordered segments: {'kind': 'html', 'html'} or {'kind': 'base', 'index'}.

    Structured sections (Observations, Relations, Diary) are left out when drop_structured is
    set; their data lives in the parsed note. Bases blocks become 'base' segments carrying the
    index of the block in note.bases.
    """
    segments: list[dict[str, Any]] = []
    md_buf: list[str] = []
    base_index = 0
    note_dir = posixpath.dirname(note.path)
    first_h1_dropped = False

    def flush() -> None:
        nonlocal md_buf
        text = "\n".join(md_buf).strip("\n")
        md_buf = []
        if text.strip():
            html = render_markdown(
                text, resolve=resolve, resolve_path=resolve_path, note_dir=note_dir
            )
            if html.strip():
                segments.append({"kind": "html", "html": html})

    for section in note.sections:
        key = (section.heading or "").strip().lower()
        if drop_structured and key in STRUCTURED_SECTIONS and section.level == 2:
            # Count the base blocks inside so later indexes stay aligned.
            for kind, _ in _split_on_bases(section.lines):
                if kind == "base":
                    base_index += 1
            continue
        lines = section.lines
        if not first_h1_dropped and section.heading is not None and section.level == 1:
            lines = _drop_title_heading(section, note.title)
            first_h1_dropped = True
        for kind, chunk in _split_on_bases(lines):
            if kind == "md":
                md_buf.append(chunk)
            else:
                flush()
                segments.append({"kind": "base", "index": base_index})
                base_index += 1
    flush()
    return segments
