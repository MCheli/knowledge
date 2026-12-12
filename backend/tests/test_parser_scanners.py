"""The parser's string scanners give the same results as the expressions they replaced.

The reference expressions below are the ones the parser used before. Each scanner is compared
with its reference on every line and note of the fixture vault and the generated demo vault, on
hand-picked edge cases and on seeded random text, and is timed on long repetitive input.
"""

from __future__ import annotations

import datetime as dt
import random
import re
import time
from pathlib import Path

import pytest

from app.services.demo_seed import write_vault
from app.vault import parser
from app.vault.parser import (
    WIKILINK_RE,
    _blank_comments,
    _split_sentences,
    _strip_md_links,
    _strip_tags,
    match_heading,
    match_observation,
    parse_note,
    plain_text,
)

REF_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
REF_OBSERVATION_RE = re.compile(r"^\s*[-*]\s+\[([^\]]+)\]\s*(.+?)\s*$")
REF_COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
REF_MD_LINK_RE = re.compile(r"\[([^\]]*)\]\([^)]*\)")
REF_TAG_RE = re.compile(r"<[^>]+>")
REF_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z0-9\[\"'(])")

FIXTURES = Path(__file__).resolve().parents[2] / "tests" / "fixtures"


def ref_heading(line: str) -> tuple[int, str] | None:
    m = REF_HEADING_RE.match(line)
    return (len(m.group(1)), m.group(2).strip()) if m else None


def ref_observation(line: str) -> tuple[str, str] | None:
    m = REF_OBSERVATION_RE.match(line)
    return (m.group(1).strip(), m.group(2).strip()) if m else None


def ref_blank_comments(text: str) -> str:
    return REF_COMMENT_RE.sub(lambda m: re.sub(r"[^\n]", " ", m.group(0)), text)


def ref_strip_md_links(text: str) -> str:
    return REF_MD_LINK_RE.sub(lambda m: m.group(1), text)


def ref_strip_tags(text: str) -> str:
    return REF_TAG_RE.sub("", text)


def ref_split_sentences(text: str) -> list[str]:
    return REF_SENTENCE_SPLIT_RE.split(text)


def ref_plain_text(markdown: str) -> str:
    out = WIKILINK_RE.sub(lambda m: (m.group(2) or m.group(1)).strip(), markdown)
    out = REF_MD_LINK_RE.sub(lambda m: m.group(1), out)
    out = re.sub(r"[*_`]{1,3}", "", out)
    out = REF_TAG_RE.sub("", out)
    return re.sub(r"\s+", " ", out).strip()


# (scanner, reference) pairs that take one line, and pairs that take any text.
LINE_PAIRS = [
    (match_heading, ref_heading),
    (match_observation, ref_observation),
    (_split_sentences, ref_split_sentences),
]
TEXT_PAIRS = [
    (_blank_comments, ref_blank_comments),
    (_strip_md_links, ref_strip_md_links),
    (_strip_tags, ref_strip_tags),
    (plain_text, ref_plain_text),
]


def assert_same(text: str) -> None:
    for new, ref in TEXT_PAIRS:
        assert new(text) == ref(text), (new.__name__, text)
    for line in text.split("\n"):
        for new, ref in LINE_PAIRS + TEXT_PAIRS:
            assert new(line) == ref(line), (new.__name__, line)


def vault_texts() -> list[str]:
    texts = [p.read_text(encoding="utf-8") for p in sorted(FIXTURES.rglob("*.md"))]
    assert len(texts) > 20
    return texts


def test_scanners_match_the_references_on_the_fixture_vault():
    for text in vault_texts():
        assert_same(text)


def test_scanners_match_the_references_on_the_demo_vault(tmp_path):
    write_vault(tmp_path / "vault", dt.date(2026, 11, 28))
    texts = [p.read_text(encoding="utf-8") for p in sorted((tmp_path / "vault").rglob("*.md"))]
    assert len(texts) > 50
    for text in texts:
        assert_same(text)


EDGE_CASES = [
    "",
    "#",
    "# ",
    "#  ",
    "#\t\t",
    "# #",
    "# ##",
    "# ## ",
    "# a #",
    "# a#",
    "# a # #",
    "# a ## b ##  ",
    "## Title ##",
    "##Title",
    "####### seven",
    "###### six",
    " # indented",
    "# nbsp heading ",
    "# \x1c\x1d",
    "#   ###   ",
    "- [fact] text",
    "- [fact]",
    "- [fact] ",
    "- [fact]  ",
    "- [fact]text  ",
    "* [a b]   spaced   out   ",
    "  - [x] done",
    "- [] empty",
    "- [a]] b",
    "-[a] b",
    "- [a",
    "<!---->",
    "<!-->",
    "<!--->",
    "a <!-- b --> c <!-- d",
    "<!-- a\nb --> c\n<!-- d -->",
    "<!-- <!-- --> -->",
    "--> <!-- x -->",
    "[a](b)",
    "[a]( b ) [c](d",
    "[[a]](b)",
    "[a][b](c)",
    "[a\nb](c\nd)",
    "[](x)",
    "[a]()",
    "[a] (b)",
    "](x) [",
    "[[[[a](b)",
    "<>",
    "<a>",
    "<<a>>",
    "<> <b> <",
    "a < b > c",
    "<\n>",
    "One. Two",
    "One.  Two! three? Four",
    "One.\tTwo. Three",
    'He said. "Quote" and. (paren) and. [[Link]] and. 9 lives. lower',
    "End. ",
    "End.   ",
    ". A",
    "a.b. C",
    "what?! Really",
]


@pytest.mark.parametrize("text", EDGE_CASES)
def test_scanners_match_the_references_on_edge_cases(text):
    assert_same(text)


def test_scanners_match_the_references_on_random_text():
    rng = random.Random(20261212)
    alphabet = [
        *"#-*[]()<>!.?|`_ab Z9\"'",
        *"  \t\t\n\n",
        " ",
        " ",
        "\x0b",
        "\x1c",
        "\r",
        "<!--",
        "-->",
        "](",
        "[[",
        "]]",
        "# ",
        "- [",
        "] ",
        ". ",
    ]
    for _ in range(40000):
        text = "".join(rng.choice(alphabet) for _ in range(rng.randint(0, 24)))
        assert_same(text)


def test_parse_note_is_unchanged_on_the_fixture_vault(monkeypatch):
    """The whole parse, with the scanners swapped for the reference expressions, is identical."""
    texts = vault_texts()
    new = [parse_note(f"notes/n{i}.md", t) for i, t in enumerate(texts)]
    monkeypatch.setattr(parser, "match_heading", ref_heading)
    monkeypatch.setattr(parser, "match_observation", ref_observation)
    monkeypatch.setattr(parser, "_blank_comments", ref_blank_comments)
    monkeypatch.setattr(parser, "_strip_md_links", ref_strip_md_links)
    monkeypatch.setattr(parser, "_strip_tags", ref_strip_tags)
    monkeypatch.setattr(parser, "_split_sentences", ref_split_sentences)
    old = [parse_note(f"notes/n{i}.md", t) for i, t in enumerate(texts)]
    assert new == old
    assert sum(len(n.links) for n in new) > 50
    assert sum(len(n.observations) for n in new) > 10


N = 200_000
LONG_INPUTS = [
    "# a" + " " * N + "b",
    "#" + " " * N,
    "- [c] a" + " " * N + "b",
    "- [c]" + " " * N,
    "<!--" * N,
    "<!-- " * N + "\n# Heading\n",
    "[" * N,
    "[](" * N,
    "[a]" * N,
    "<" * N,
    "<>" * N,
    "a." + " " * N + "b",
    ". " * N,
    "[[a|" * N,
]


@pytest.mark.parametrize("index", range(len(LONG_INPUTS)))
def test_long_repetitive_input_parses_quickly(index):
    text = LONG_INPUTS[index]
    start = time.perf_counter()
    for new, _ in LINE_PAIRS + TEXT_PAIRS:
        new(text)
    parse_note("notes/long.md", "---\ntitle: Long\n---\n" + text + "\n\n## Observations\n" + text)
    # Each of these takes well under a second.
    assert time.perf_counter() - start < 10
