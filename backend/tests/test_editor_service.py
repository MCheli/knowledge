"""Pure pieces of the editor: paths, composing files, templates, section appends."""

from __future__ import annotations

import pytest

from app.services.editor import (
    EditorError,
    Template,
    appended_section_body,
    compose,
    dump_front_matter,
    fill_template,
    find_section,
    normalise_path,
    raw_from_text,
)

TEMPLATE_TEXT = """---
title: Note Title
type: person | place | organisation | project | thing | technology | topic | event
categories:
  - "[[Map]]"
tags:
  - type-tag
aliases:
  - Nickname
status: active | past | retired | superseded
updated: YYYY-MM-DD
source: ai-compiled | stated | derived
permalink: main/templates/knowledge
---

# Note Title

One-paragraph summary with inline [[links]].

## Observations
- [category] fact

## Relations
- related_to [[Target]]
"""


def test_normalise_path():
    assert normalise_path("knowledge/Alice Example") == "knowledge/Alice Example.md"
    assert normalise_path("/knowledge/A.md/") == "knowledge/A.md"
    assert normalise_path("a\\b") == "a/b.md"
    for bad in ("", "../x", "a/../b", "a/.hidden", "a//b", "a/./b"):
        with pytest.raises(EditorError):
            normalise_path(bad)


def test_raw_from_text_splits_and_keeps_front_matter_text():
    raw = raw_from_text("x.md", "---\ntitle: X\nn: 1\n---\n\nbody\n")
    assert raw.front_matter == {"title": "X", "n": 1}
    assert raw.front_matter_text == "title: X\nn: 1"
    assert raw.body == "\nbody\n"
    assert raw.front_matter_error is None
    plain = raw_from_text("y.md", "no front matter\n")
    assert plain.front_matter == {} and plain.front_matter_text is None
    assert plain.body == "no front matter\n"


def test_compose_round_trips_and_dumps():
    original = raw_from_text("x.md", "---\ntitle: X\n---\n\nbody\n")
    assert compose(original.front_matter, original.body, original) == original.text
    assert compose({}, "just a body") == "just a body\n"
    out = compose({"title": "T", "tags": ["a", "b"], "note": "line1\nline2"}, "# T\n")
    assert out == "---\ntitle: T\ntags:\n- a\n- b\nnote: |-\n  line1\n  line2\n---\n\n# T\n"
    assert dump_front_matter({}) == ""


def test_fill_template_picks_options_and_fills_placeholders():
    tpl = Template("templates/knowledge.md", "knowledge", TEMPLATE_TEXT, ("person", "place"))
    fm, body = fill_template(
        tpl, title="Rusty Van", note_type="thing", maps=["Vehicles"], today="2026-11-24"
    )
    assert fm == {
        "title": "Rusty Van",
        "type": "thing",
        "categories": ["[[Vehicles]]"],
        "tags": ["thing"],
        "aliases": [],
        "status": "active",
        "updated": "2026-11-24",
        "source": "ai-compiled",
    }
    assert body.startswith("# Rusty Van\n")
    assert "- [category] fact" not in body and "[[Target]]" not in body
    assert "## Observations" in body and "## Relations" in body
    # No type: the first option; no maps: the placeholder map is dropped.
    fm, _ = fill_template(tpl, title="T", note_type=None, today="2026-11-24")
    assert fm["type"] == "person" and fm["categories"] == [] and fm["tags"] == []
    # No template at all.
    fm, body = fill_template(
        None, title="T", note_type="topic", maps=["[[Hobbies]]"], today="2026-11-24"
    )
    assert fm == {
        "title": "T",
        "type": "topic",
        "categories": ["[[Hobbies]]"],
        "updated": "2026-11-24",
    }
    assert body == "# T\n\n"


def test_section_append_keeps_subsections_out():
    body = (
        "# T\n\n## Observations\n\n- [a] one\n\n### Sub\n\n- deeper\n\n## Relations\n\n- x [[Y]]\n"
    )
    section = find_section(body, "observations")
    assert section is not None and section.heading == "Observations"
    assert appended_section_body(section, "- [b] two\n") == "- [a] one\n- [b] two"
    assert find_section(body, "Nope") is None
