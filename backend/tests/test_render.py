"""Markdown rendering: wikilinks, callouts, task lists, tables, sanitising, segments."""

from __future__ import annotations

from app.index.builder import build_resolver, parse_vault
from app.vault.parser import parse_note
from app.vault.render import note_href, render_markdown, render_segments, sanitize
from tests.conftest import FIXTURE_VAULT

_NOTES = [n for n, _ in parse_vault(FIXTURE_VAULT)]
_RESOLVER = build_resolver(_NOTES)
_PATHS = {n.path for n in _NOTES}


def resolve(target: str) -> str | None:
    return _RESOLVER.resolve(target)


def resolve_path(path: str) -> str | None:
    return path if path in _PATHS else None


def test_wikilinks_become_in_app_links_and_unresolved_become_spans():
    html = render_markdown(
        "See [[Alice Example|Alice]], [[ali]] and [[Nobody Here]].", resolve=resolve
    )
    assert (
        '<a class="wikilink" href="/notes/knowledge/Alice%20Example.md"' in html
        or '<a class="wikilink" href="/notes/knowledge/Alice Example.md"' in html
    )
    assert ">Alice</a>" in html
    assert ">ali</a>" in html  # alias resolution, case-insensitive
    assert '<span class="wikilink-unresolved"' in html and "Nobody Here</span>" in html
    assert 'rel="noopener noreferrer"' in html


def test_date_links_point_at_the_diary_route():
    html = render_markdown("On [[2026-11-20]] we mulched.", resolve=resolve)
    assert 'href="/diary/2026-11-20"' in html
    assert note_href("03-diary/2026/11/2026-11-20.md") == "/diary/2026-11-20"
    assert note_href("knowledge/X.md") == "/notes/knowledge/X.md"


def test_callouts_checkboxes_tables_and_code():
    note = parse_note(
        "knowledge/Woodworking.md",
        (FIXTURE_VAULT / "knowledge/Woodworking.md").read_text(),
    )
    segments = render_segments(note, resolve=resolve, resolve_path=resolve_path)
    html = "".join(s["html"] for s in segments if s["kind"] == "html")
    assert 'class="callout callout-note"' in html
    assert 'class="callout-title">Shop note</p>' in html
    assert "<blockquote>" in html  # the plain quote stays plain
    assert 'type="checkbox"' in html and "checked" in html
    assert "<table>" in html and "<th>Tool</th>" in html
    assert "<code" in html and "[[Not A Link]]" in html  # inside a code fence, not a link
    assert "Also Not A Link" not in html  # comments are stripped
    assert "<h1" not in html  # the title heading is dropped
    # Structured sections are not in the HTML.
    assert "Observations" not in html and "Relations" not in html


def test_relative_markdown_links_resolve_to_notes():
    note = parse_note(
        "03-diary/2026/11/2026-11-20.md",
        (FIXTURE_VAULT / "03-diary/2026/11/2026-11-20.md").read_text(),
    )
    segments = render_segments(note, resolve=resolve, resolve_path=resolve_path)
    html = segments[0]["html"]
    assert 'href="/notes/03-diary/2026/11/_month-summary.md"' in html
    assert 'href="/notes/03-diary/2026/_year-summary.md"' in html


def test_base_segments_keep_their_index():
    note = parse_note("maps/Vehicles.md", (FIXTURE_VAULT / "maps/Vehicles.md").read_text())
    segments = render_segments(note, resolve=resolve, resolve_path=resolve_path)
    kinds = [s["kind"] for s in segments]
    assert kinds == ["html", "base"]
    assert segments[1]["index"] == 0
    # The Diary section of an atomic note is dropped along with its base block.
    note = parse_note(
        "knowledge/Alice Example.md",
        (FIXTURE_VAULT / "knowledge/Alice Example.md").read_text(),
    )
    segments = render_segments(note, resolve=resolve, resolve_path=resolve_path)
    assert [s["kind"] for s in segments] == ["html"]


def test_html_is_sanitised():
    html = render_markdown('<script>alert(1)</script><a href="javascript:x">x</a>\n\n**ok**')
    assert "<script" not in html
    assert "javascript:" not in html
    assert "<strong>ok</strong>" in html
    assert sanitize('<img src="x" onerror="alert(1)">') == '<img src="x">'
