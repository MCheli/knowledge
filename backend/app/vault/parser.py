"""Parse one vault note into structured data.

A note is YAML front matter plus a Markdown body. The body of an atomic note has a summary
paragraph, "## Observations" (`- [category] fact`), "## Relations" (`- relation_type [[Target]]`)
and "## Diary" (an Obsidian Bases block). Everything here is pure: no I/O, no database.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

import yaml

DIARY_FOLDER = "03-diary"
DIARY_DAY_RE = re.compile(r"^03-diary/(\d{4})/(\d{2})/(\d{4}-\d{2}-\d{2})\.md$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

# [[Target]], [[Target|alias]], [[Target#heading]] (heading ignored), never nested brackets.
WIKILINK_RE = re.compile(r"\[\[([^\[\]|#]+?)(?:#[^\[\]|]*)?(?:\|([^\[\]]*))?\]\]")
OBSERVATION_RE = re.compile(r"^\s*[-*]\s+\[([^\]]+)\]\s*(.+?)\s*$")
RELATION_RE = re.compile(r"^\s*[-*]\s+([a-z][a-z0-9_]*)\s+(\[\[[^\]]+\]\])")
HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
FENCE_RE = re.compile(r"^(\s{0,3})(`{3,}|~{3,})\s*([^\s`]*)")
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
LIST_MARKER_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?")
MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\[\"'(])")

FOLDER_TYPES = {
    "01-about-me": "about",
    "02-systems": "system",
    "maps": "map",
    "templates": "template",
}

MAP_TABLE_DEFAULT_ORDER = ["file.name", "type", "status", "updated"]


@dataclass
class Link:
    target_raw: str
    alias: str | None
    kind: str  # inline | relation:<type> | category
    line: int
    section: str | None
    context: str

    @property
    def display(self) -> str:
        return self.alias if self.alias else self.target_raw


@dataclass
class Observation:
    category: str
    text: str
    position: int


@dataclass
class Relation:
    relation_type: str
    target_raw: str
    alias: str | None


@dataclass
class BaseView:
    """An Obsidian Bases block. kind: diary_backlinks | map_table | unsupported."""

    kind: str
    raw: str
    map_name: str | None = None
    order: list[str] = field(default_factory=list)
    sort: list[dict[str, str]] = field(default_factory=list)
    name: str | None = None
    position: int = 0  # index among the note's base blocks, in document order


@dataclass
class Section:
    heading: str | None
    level: int
    start: int  # 0-based line index of the heading (or 0 for the preamble)
    end: int  # exclusive
    lines: list[str]


@dataclass
class ParsedNote:
    path: str
    basename: str
    folder: str
    title: str
    heading: str | None
    type: str
    status: str | None
    updated: str | None
    date: str | None
    maps: list[str]
    tags: list[str]
    aliases: list[str]
    properties: dict[str, Any]
    front_matter: dict[str, Any]
    summary: str
    summary_short: str
    word_count: int
    links: list[Link]
    observations: list[Observation]
    relations: list[Relation]
    bases: list[BaseView]
    sections: list[Section]
    body: str
    body_start_line: int
    is_diary_day: bool
    is_underscore: bool
    front_matter_error: str | None = None

    @property
    def diary_date(self) -> str | None:
        return self.date if self.is_diary_day else None


# ---------------------------------------------------------------------------
# Front matter
# ---------------------------------------------------------------------------


def _normalise_yaml(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _normalise_yaml(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_normalise_yaml(v) for v in value]
    if isinstance(value, dt.datetime | dt.date):
        return value.isoformat()
    return value


def split_front_matter(text: str) -> tuple[dict[str, Any], str, int, str | None]:
    """Return (front_matter, body, body_start_line, error)."""
    lines = text.split("\n")
    if not lines or lines[0].strip() != "---":
        return {}, text, 0, None
    for i in range(1, len(lines)):
        if lines[i].strip() in ("---", "..."):
            raw = "\n".join(lines[1:i])
            body = "\n".join(lines[i + 1 :])
            try:
                data = yaml.safe_load(raw)
            except yaml.YAMLError as exc:
                return {}, body, i + 1, f"front matter is not valid YAML: {exc}"
            if data is None:
                return {}, body, i + 1, None
            if not isinstance(data, dict):
                return {}, body, i + 1, "front matter is not a mapping"
            return _normalise_yaml(data), body, i + 1, None
    return {}, text, 0, "front matter never closed"


def _as_str_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value] if value.strip() else []
    if isinstance(value, list):
        return [str(v).strip() for v in value if v is not None and str(v).strip()]
    return [str(value)]


def wikilink_target(value: str) -> str:
    """'[[Vehicles]]' or '[[Vehicles|cars]]' -> 'Vehicles'; plain text passes through."""
    m = WIKILINK_RE.fullmatch(value.strip())
    if m:
        return m.group(1).strip()
    return value.strip().strip("[]").split("|")[0].strip()


# ---------------------------------------------------------------------------
# Body scanning
# ---------------------------------------------------------------------------


def _blank_comments(text: str) -> str:
    """Replace HTML comment contents with spaces, keeping line numbers stable."""

    def repl(m: re.Match) -> str:
        return re.sub(r"[^\n]", " ", m.group(0))

    return COMMENT_RE.sub(repl, text)


def scan_body(
    body: str,
) -> tuple[list[str], list[str], list[Section], list[tuple[str, int]]]:
    """Split the body into lines and sections and find the Bases blocks.

    Returns (lines, clean_lines, sections, base_blocks). clean_lines has comments and fenced
    code blanked out so link extraction never sees them. base_blocks is [(yaml, position)].
    """
    text = _blank_comments(body)
    lines = body.split("\n")
    clean = text.split("\n")
    sections: list[Section] = []
    base_blocks: list[tuple[str, int]] = []
    fence: tuple[str, int, str] | None = None  # (marker, indent, info)
    fence_buf: list[str] = []
    current = Section(None, 0, 0, 0, [])
    for i, line in enumerate(lines):
        if fence is not None:
            m = FENCE_RE.match(line)
            if m and m.group(2)[0] == fence[0][0] and len(m.group(2)) >= len(fence[0]):
                if fence[2] == "base":
                    base_blocks.append(("\n".join(fence_buf), len(base_blocks)))
                fence = None
                fence_buf = []
            else:
                fence_buf.append(line)
                clean[i] = ""
            current.lines.append(line)
            continue
        m = FENCE_RE.match(line)
        if m:
            fence = (m.group(2), len(m.group(1)), m.group(3).lower())
            current.lines.append(line)
            continue
        h = HEADING_RE.match(clean[i])
        if h and len(h.group(1)) <= 2:
            current.end = i
            sections.append(current)
            current = Section(h.group(2).strip(), len(h.group(1)), i, i, [line])
            continue
        current.lines.append(line)
    if fence is not None and fence[2] == "base":
        base_blocks.append(("\n".join(fence_buf), len(base_blocks)))
    current.end = len(lines)
    sections.append(current)
    return lines, clean, sections, base_blocks


def _section_for_line(sections: list[Section], line: int) -> Section | None:
    for s in sections:
        if s.start <= line < s.end:
            return s
    return None


def _section_key(heading: str | None) -> str:
    return (heading or "").strip().lower()


def plain_text(markdown: str) -> str:
    """Strip wikilinks, markdown links and emphasis for snippets and summaries."""
    out = WIKILINK_RE.sub(lambda m: (m.group(2) or m.group(1)).strip(), markdown)
    out = MD_LINK_RE.sub(lambda m: m.group(1), out)
    out = re.sub(r"[*_`]{1,3}", "", out)
    out = re.sub(r"<[^>]+>", "", out)
    return re.sub(r"\s+", " ", out).strip()


def sentence_around(line: str, needle: str) -> str:
    """The sentence of `line` containing `needle` (a raw [[link]]), as plain text."""
    stripped = LIST_MARKER_RE.sub("", line.strip()).lstrip("> ")
    parts = SENTENCE_SPLIT_RE.split(stripped)
    for part in parts:
        if needle in part:
            return plain_text(part)[:300]
    return plain_text(stripped)[:300]


def paragraphs_by_line(clean: list[str]) -> list[str]:
    """For each line, the text of the paragraph it belongs to (hard-wrapped lines joined).

    A blank line, a heading or a new list item starts a new paragraph.
    """
    out = [""] * len(clean)
    start = 0
    while start < len(clean):
        if not clean[start].strip():
            start += 1
            continue
        end = start + 1
        while end < len(clean):
            nxt = clean[end]
            if not nxt.strip() or HEADING_RE.match(nxt) or LIST_MARKER_RE.match(nxt):
                break
            if nxt.lstrip().startswith((">", "|")) != clean[start].lstrip().startswith((">", "|")):
                break
            end += 1
        text = " ".join(line.strip() for line in clean[start:end])
        for i in range(start, end):
            out[i] = text
        start = end
    return out


def extract_links(clean: list[str], sections: list[Section]) -> tuple[list[Link], list[Relation]]:
    links: list[Link] = []
    relations: list[Relation] = []
    paragraphs = paragraphs_by_line(clean)
    for i, line in enumerate(clean):
        if "[[" not in line:
            continue
        section = _section_for_line(sections, i)
        heading = section.heading if section else None
        in_relations = _section_key(heading) == "relations"
        rel = RELATION_RE.match(line) if in_relations else None
        for m in WIKILINK_RE.finditer(line):
            target = m.group(1).strip()
            alias = m.group(2).strip() if m.group(2) is not None else None
            if not target:
                continue
            kind = "inline"
            if rel and m.group(0) == rel.group(2):
                kind = f"relation:{rel.group(1)}"
                relations.append(Relation(rel.group(1), target, alias))
            links.append(
                Link(
                    target_raw=target,
                    alias=alias or None,
                    kind=kind,
                    line=i,
                    section=heading,
                    context=sentence_around(paragraphs[i] or line, m.group(0)),
                )
            )
    return links, relations


def extract_observations(sections: list[Section]) -> list[Observation]:
    out: list[Observation] = []
    for s in sections:
        if _section_key(s.heading) != "observations":
            continue
        for line in s.lines[1:]:
            m = OBSERVATION_RE.match(line)
            if m:
                out.append(Observation(m.group(1).strip(), m.group(2).strip(), len(out)))
    return out


# ---------------------------------------------------------------------------
# Bases blocks
# ---------------------------------------------------------------------------

_MAP_FILTER_RE = re.compile(r'^categories\.contains\(\s*link\(\s*"([^"]+)"\s*\)\s*\)$')
_DIARY_FILTERS = {'file.inFolder("03-diary")', "file.hasLink(this.file)"}


def classify_base(raw: str, position: int = 0) -> BaseView:
    try:
        data = yaml.safe_load(raw)
    except yaml.YAMLError:
        return BaseView(kind="unsupported", raw=raw, position=position)
    if not isinstance(data, dict):
        return BaseView(kind="unsupported", raw=raw, position=position)
    filters = data.get("filters")
    conds: list[str] = []
    if isinstance(filters, dict) and isinstance(filters.get("and"), list):
        conds = [str(c).strip() for c in filters["and"]]
        if set(filters) != {"and"}:
            return BaseView(kind="unsupported", raw=raw, position=position)
    elif isinstance(filters, str):
        conds = [filters.strip()]
    else:
        return BaseView(kind="unsupported", raw=raw, position=position)
    views = data.get("views") or []
    view = views[0] if isinstance(views, list) and views and isinstance(views[0], dict) else {}
    name = str(view.get("name")) if view.get("name") else None
    sort: list[dict[str, str]] = []
    for s in view.get("sort") or []:
        if isinstance(s, dict) and s.get("property"):
            sort.append(
                {
                    "property": str(s["property"]),
                    "direction": str(s.get("direction", "ASC")),
                }
            )
    normalised = {c.replace(" ", "") for c in conds}
    if normalised == {c.replace(" ", "") for c in _DIARY_FILTERS}:
        return BaseView(
            kind="diary_backlinks",
            raw=raw,
            sort=sort or [{"property": "file.name", "direction": "DESC"}],
            name=name,
            position=position,
        )
    if len(conds) == 1:
        m = _MAP_FILTER_RE.match(conds[0])
        if m:
            order = [str(o) for o in (view.get("order") or [])] or list(MAP_TABLE_DEFAULT_ORDER)
            return BaseView(
                kind="map_table",
                raw=raw,
                map_name=m.group(1),
                order=order,
                sort=sort,
                name=name,
                position=position,
            )
    return BaseView(kind="unsupported", raw=raw, position=position)


# ---------------------------------------------------------------------------
# Summary and word count
# ---------------------------------------------------------------------------


def _first_paragraph(lines: list[str]) -> str:
    """The first run of ordinary text lines (no headings, fences, quotes, lists, comments)."""
    para: list[str] = []
    in_fence = False
    for line in lines:
        s = line.strip()
        if FENCE_RE.match(line):
            in_fence = not in_fence
            if para:
                break
            continue
        if in_fence:
            continue
        if not s:
            if para:
                break
            continue
        if s.startswith(("#", ">", "<!--", "|", "```")) or LIST_MARKER_RE.match(line):
            if para:
                break
            continue
        if s.lower().startswith("part of ") and not para:
            continue
        para.append(s)
    return plain_text(" ".join(para))


def summarise(sections: list[Section]) -> str:
    for s in sections:
        if _section_key(s.heading) == "summary":
            text = _first_paragraph(s.lines[1:])
            if text:
                return text
    for s in sections:
        text = _first_paragraph(s.lines[1:] if s.heading else s.lines)
        if text:
            return text
    return ""


def shorten(text: str, limit: int = 160) -> str:
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0]
    return cut.rstrip(",;:") + "…"


def count_words(clean_lines: list[str]) -> int:
    return sum(len(re.findall(r"[\w'’-]+", line)) for line in clean_lines)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def derive_type(path: str, fm_type: Any) -> str:
    """Diary days are always 'diary' (their front matter varies); otherwise front matter wins."""
    if DIARY_DAY_RE.match(path):
        return "diary"
    if isinstance(fm_type, str) and fm_type.strip():
        return fm_type.strip().lower()
    folder = path.split("/")[0]
    if folder == DIARY_FOLDER:
        return "summary"
    return FOLDER_TYPES.get(folder, "note")


def parse_note(path: str, text: str) -> ParsedNote:
    """Parse a note. `path` is vault-relative with forward slashes."""
    fm, body, body_start, fm_error = split_front_matter(text)
    lines, clean, sections, base_raw = scan_body(body)
    links, relations = extract_links(clean, sections)
    basename = PurePosixPath(path).stem
    maps = [wikilink_target(c) for c in _as_str_list(fm.get("categories"))]
    for m in maps:
        links.append(Link(m, None, "category", -1, None, ""))
    heading = None
    for s in sections:
        if s.heading is not None and s.level == 1:
            heading = s.heading
            break
    day = DIARY_DAY_RE.match(path)
    date = fm.get("date")
    date = str(date) if date is not None else (day.group(3) if day else None)
    known = {
        "title",
        "type",
        "categories",
        "tags",
        "aliases",
        "status",
        "updated",
        "date",
    }
    properties = {k: v for k, v in fm.items() if k not in known}
    summary = summarise(sections)
    return ParsedNote(
        path=path,
        basename=basename,
        folder=path.split("/")[0] if "/" in path else "",
        title=str(fm.get("title") or basename),
        heading=heading,
        type=derive_type(path, fm.get("type")),
        status=str(fm["status"]) if fm.get("status") is not None else None,
        updated=str(fm["updated"]) if fm.get("updated") is not None else None,
        date=date,
        maps=maps,
        tags=_as_str_list(fm.get("tags")),
        aliases=_as_str_list(fm.get("aliases")),
        properties=properties,
        front_matter=fm,
        summary=summary,
        summary_short=shorten(summary),
        word_count=count_words(clean),
        links=links,
        observations=extract_observations(sections),
        relations=relations,
        bases=[classify_base(raw, pos) for raw, pos in base_raw],
        sections=sections,
        body=body,
        body_start_line=body_start,
        is_diary_day=bool(day),
        is_underscore=basename.startswith("_"),
        front_matter_error=fm_error,
    )
