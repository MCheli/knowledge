"""Parsing one note: front matter, links, observations, relations, Bases blocks, summary."""

from __future__ import annotations

from pathlib import Path

from app.vault.parser import (
    classify_base,
    derive_type,
    parse_note,
    sentence_around,
    split_front_matter,
    wikilink_target,
)
from tests.conftest import FIXTURE_VAULT


def load(rel: str):
    return parse_note(rel, (FIXTURE_VAULT / rel).read_text())


def test_front_matter_fields_and_unknown_properties():
    n = load("knowledge/Alice Example.md")
    assert n.title == "Alice Example"
    assert n.type == "person"
    assert n.status == "active"
    assert n.updated == "2026-11-22"
    assert n.maps == ["People", "Family"]
    assert n.tags == ["person", "area/family"]
    assert n.aliases == ["Ali", "A. Example"]
    # Type-specific and unknown keys are kept generically.
    assert n.properties["relationship"] == "sister"
    assert n.properties["birthday"] == "1990-05-04"  # dates come back as ISO strings
    assert "title" not in n.properties
    assert n.heading == "Alice Example"
    assert n.front_matter_error is None


def test_summary_is_first_paragraph_after_heading():
    n = load("knowledge/Alice Example.md")
    assert n.summary.startswith("Alice is the narrator's sister. She lives in Example Town")
    assert "[[" not in n.summary
    assert "the garden" in n.summary  # alias text, not the target


def test_diary_summary_section_wins_and_part_of_line_is_skipped():
    n = load("03-diary/2026/11/2026-11-20.md")
    assert n.is_diary_day
    assert n.date == "2026-11-20"
    assert n.type == "diary"
    assert n.summary.startswith("A home day that ended in the garden.")
    assert n.heading == "Friday, November 20, 2026"


def test_observations_grouped_by_category():
    n = load("knowledge/Alice Example.md")
    cats = [(o.category, o.text) for o in n.observations]
    assert ("fact", "Lives on Maple Street in Example Town") in cats
    assert ("history", "Moved to Example Town in 2019") in cats
    assert ("preference", "Prefers tea to coffee") in cats
    assert len(n.observations) == 4


def test_relations_are_typed_and_not_duplicated_as_inline_links():
    n = load("knowledge/Alice Example.md")
    rels = {(r.relation_type, r.target_raw) for r in n.relations}
    assert rels == {
        ("family_of", "Sam Example"),
        ("lives_in", "Example Town"),
        ("friend_of", "Bob Example"),
        ("works_on", "Garden Project"),
    }
    kinds = {(link.target_raw, link.kind) for link in n.links}
    assert ("Sam Example", "relation:family_of") in kinds
    assert ("Sam Example", "inline") in kinds  # also mentioned in the summary
    assert ("Garden Project", "relation:works_on") in kinds


def test_category_links_from_front_matter():
    n = load("knowledge/Alice Example.md")
    assert {link.target_raw for link in n.links if link.kind == "category"} == {
        "People",
        "Family",
    }


def test_aliased_links_keep_alias_and_sentence_context():
    n = load("03-diary/2026/11/2026-11-20.md")
    truck = next(link for link in n.links if link.target_raw == "Kei Truck")
    assert truck.alias is None
    alice = next(link for link in n.links if link.target_raw == "Alice Example")
    assert alice.alias == "Alice"
    assert alice.context.startswith("Alice drove the Kei Truck to the hardware store")
    assert "[[" not in alice.context


def test_links_in_code_fences_and_comments_are_ignored():
    n = load("knowledge/Woodworking.md")
    targets = {link.target_raw for link in n.links}
    assert "Not A Link" not in targets
    assert "Also Not A Link" not in targets
    assert "Garden Project" in targets
    assert "Bob Example" in targets  # inside a callout


def test_date_links_and_case_insensitive_targets_are_extracted_raw():
    n = load("knowledge/Mystery Gadget.md")
    targets = [link.target_raw for link in n.links]
    assert "alice example" in targets
    assert "Ali" in targets
    assert "A. Example" in targets
    assert "Nobody Here" in targets
    assert "2026-11-20" in targets


def test_bases_pattern_one_diary_backlinks():
    n = load("knowledge/Alice Example.md")
    assert len(n.bases) == 1
    b = n.bases[0]
    assert b.kind == "diary_backlinks"
    assert b.sort == [{"property": "file.name", "direction": "DESC"}]


def test_bases_pattern_two_map_table_with_order():
    n = load("maps/Vehicles.md")
    b = n.bases[0]
    assert b.kind == "map_table"
    assert b.map_name == "Vehicles"
    assert b.order == ["file.name", "model", "status", "updated"]


def test_bases_map_table_default_order():
    b = classify_base(
        'filters:\n  and:\n    - categories.contains(link("Friends"))\nviews:\n  - type: table\n'
    )
    assert b.kind == "map_table"
    assert b.order == ["file.name", "type", "status", "updated"]


def test_bases_other_patterns_are_unsupported_with_raw_yaml():
    n = load("maps/Recently changed by AI.md")
    assert n.bases[0].kind == "unsupported"
    assert 'source == "ai-compiled"' in n.bases[0].raw
    assert classify_base("not: [valid").kind == "unsupported"
    assert classify_base("filters:\n  or:\n    - file.hasLink(this.file)\n").kind == "unsupported"


def test_word_count_and_underscore_flag():
    n = load("03-diary/_state.md")
    assert n.is_underscore
    assert n.type == "summary"
    assert n.word_count > 20


def test_derive_type_from_folder():
    assert derive_type("03-diary/2026/11/2026-11-20.md", None) == "diary"
    assert derive_type("03-diary/2026/11/2026-11-20.md", "note") == "diary"
    assert derive_type("03-diary/2026/_year-summary.md", None) == "summary"
    assert derive_type("maps/People.md", None) == "map"
    assert derive_type("01-about-me/people.md", None) == "about"
    assert derive_type("02-systems/x.md", None) == "system"
    assert derive_type("knowledge/x.md", "Person") == "person"
    assert derive_type("knowledge/x.md", None) == "note"


def test_front_matter_edge_cases():
    fm, body, start, err = split_front_matter("no front matter\n")
    assert fm == {} and start == 0 and err is None
    fm, body, start, err = split_front_matter("---\ntitle: [bad\n---\nbody\n")
    assert fm == {} and err and body == "body\n"
    fm, body, start, err = split_front_matter("---\n- a list\n---\nbody\n")
    assert err == "front matter is not a mapping"
    fm, body, start, err = split_front_matter("---\ntitle: x\n")
    assert err == "front matter never closed"


def test_wikilink_target_helper():
    assert wikilink_target("[[Vehicles]]") == "Vehicles"
    assert wikilink_target("[[Vehicles|cars]]") == "Vehicles"
    assert wikilink_target("Vehicles") == "Vehicles"


def test_sentence_around_picks_the_sentence_with_the_link():
    line = "- First thing. Then [[Alice Example|Alice]] arrived with pie. Later we slept."
    assert sentence_around(line, "[[Alice Example|Alice]]") == "Then Alice arrived with pie."


def test_every_fixture_note_parses():
    for path in FIXTURE_VAULT.rglob("*.md"):
        if any(p.startswith(".") for p in path.relative_to(FIXTURE_VAULT).parts):
            continue
        rel = path.relative_to(FIXTURE_VAULT).as_posix()
        parse_note(rel, Path(path).read_text())
