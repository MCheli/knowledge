"""Generate a large synthetic vault for graph performance checks. Nothing in it is real.

    python3 scripts/make_perf_vault.py                      # 700 notes, 3,000 edges, 2,300 diary days
    python3 scripts/make_perf_vault.py --notes 300 --edges 1200 --diary-days 0 --out /tmp/v

Writes `knowledge/`, `maps/`, `02-systems/` and `03-diary/YYYY/MM/` notes shaped like the real
vault (front matter, summary, Observations, Relations, Bases blocks) into --out (default
tests/fixtures/perf-vault, which is gitignored). The output is deterministic for a given seed.
The script only creates or overwrites files under --out; it never deletes anything.

Edge accounting matches GET /api/graph: one edge per distinct (source, target, kind). With
--edges E and N notes, each note gets one or two category edges to its maps and the rest are
split between inline mentions and relations, so the default graph has exactly E edges. Diary
days add their own inline edges on top (only visible with include_diary=true).
"""

from __future__ import annotations

import argparse
import datetime as dt
import math
import random
import sys
from dataclasses import dataclass, field
from pathlib import Path

TYPES = [
    ("person", 20),
    ("place", 12),
    ("project", 12),
    ("thing", 14),
    ("technology", 12),
    ("organisation", 10),
    ("event", 10),
    ("topic", 10),
]
MAP_NAMES = [
    "People",
    "Family",
    "Friends",
    "Places",
    "Travel",
    "Projects",
    "Home",
    "Garden",
    "Vehicles",
    "Hobbies",
    "Technology",
    "Homelab",
    "Organisations",
    "Events",
    "Health",
    "Money",
    "Documents",
    "Books",
    "Music",
    "Recipes",
]
# Which maps a type tends to belong to (clusters the graph the way the real vault clusters).
TYPE_MAPS = {
    "person": ["People", "Family", "Friends"],
    "place": ["Places", "Travel", "Home"],
    "project": ["Projects", "Garden", "Home", "Homelab"],
    "thing": ["Vehicles", "Home", "Documents", "Books"],
    "technology": ["Technology", "Homelab"],
    "organisation": ["Organisations", "Money"],
    "event": ["Events", "Travel"],
    "topic": ["Hobbies", "Music", "Recipes", "Health"],
}
RELATIONS = {
    "person": ["friend_of", "family_of", "works_at", "lives_in"],
    "place": ["located_in", "near"],
    "project": ["part_of", "uses", "related_to"],
    "thing": ["located_in", "supersedes", "related_to"],
    "technology": ["runs_on", "part_of", "used_by"],
    "organisation": ["based_in", "related_to"],
    "event": ["held_at", "attended_by"],
    "topic": ["related_to", "practised_at"],
}
STATUSES = ["active", "active", "active", "paused", "archived", "superseded"]
OBSERVATION_CATEGORIES = ["fact", "history", "preference", "maintenance", "idea", "quote"]
WORDS = [
    *"lumen orbit drift quiet harbour meadow lantern copper violet thistle ember willow".split(),
    *"canvas marble pebble ribbon saffron timber velvet whisper yarrow zephyr anchor beacon".split(),
    *"cedar dune fjord grove hollow island juniper kestrel lagoon moss nectar oak prairie".split(),
    *"quartz reed summit tundra umber vale wren alder brook cliff delta estuary furrow glen".split(),
]


@dataclass
class Note:
    path: str
    title: str
    type: str
    maps: list[str]
    status: str
    updated: dt.date
    words: int
    inline: list[str] = field(default_factory=list)  # titles
    relations: list[tuple[str, str]] = field(default_factory=list)  # (relation, title)


def _sentence(rng: random.Random, n: int) -> str:
    words = [rng.choice(WORDS) for _ in range(n)]
    words[0] = words[0].capitalize()
    return " ".join(words) + "."


def _paragraph(rng: random.Random, words: int) -> str:
    out: list[str] = []
    left = words
    while left > 0:
        n = min(left, rng.randint(8, 18))
        out.append(_sentence(rng, n))
        left -= n
    return " ".join(out)


def plan_notes(rng: random.Random, count: int, maps: list[str]) -> list[Note]:
    weights = [w for _, w in TYPES]
    names = [t for t, _ in TYPES]
    per_type: dict[str, int] = dict.fromkeys(names, 0)
    notes: list[Note] = []
    start = dt.date(2024, 11, 1)
    span = (dt.date(2026, 11, 22) - start).days
    for _ in range(count):
        t = rng.choices(names, weights)[0]
        per_type[t] += 1
        title = f"{t.capitalize()} {per_type[t]:03d}"
        candidates = [m for m in TYPE_MAPS[t] if m in maps] or maps[:1]
        k = 1 if rng.random() < 0.6 else 2
        note_maps = rng.sample(candidates, min(k, len(candidates)))
        # Log-normal-ish word counts so the size toggle has a real range (40 .. ~1500).
        words = int(min(1500, 40 + math.exp(rng.gauss(4.6, 0.8))))
        notes.append(
            Note(
                path=f"knowledge/{title}.md",
                title=title,
                type=t,
                maps=note_maps,
                status=rng.choice(STATUSES),
                updated=start + dt.timedelta(days=rng.randint(0, span)),
                words=words,
            )
        )
    return notes


def plan_edges(rng: random.Random, notes: list[Note], remaining: int) -> None:
    """Fill note.inline and note.relations with `remaining` more distinct edges."""
    if not notes or remaining <= 0:
        return
    by_map: dict[str, list[Note]] = {}
    for n in notes:
        for m in n.maps:
            by_map.setdefault(m, []).append(n)
    # Hubs: a few notes attract far more links (preferential attachment, power-law-ish).
    hub_weight = [1.0 + (rng.paretovariate(1.6) - 1.0) * 2 for _ in notes]
    hub_index = list(range(len(notes)))

    def pick_target(source: Note) -> Note:
        if rng.random() < 0.65:  # same cluster
            pool = by_map[rng.choice(source.maps)]
            if len(pool) > 1:
                t = rng.choice(pool)
                if t is not source:
                    return t
        t = notes[rng.choices(hub_index, hub_weight)[0]]
        return t if t is not source else notes[(notes.index(t) + 1) % len(notes)]

    placed = 0
    attempts = 0
    while placed < remaining and attempts < remaining * 20:
        attempts += 1
        # Every note gets at least one outgoing link before hubs start drawing the rest.
        src = notes[placed] if placed < len(notes) else rng.choice(notes)
        tgt = pick_target(src)
        if rng.random() < 0.55:
            if tgt.title in src.inline:
                continue
            src.inline.append(tgt.title)
        else:
            rel = rng.choice(RELATIONS[src.type])
            if (rel, tgt.title) in src.relations:
                continue
            src.relations.append((rel, tgt.title))
        placed += 1


def render_note(rng: random.Random, n: Note) -> str:
    fm = [
        "---",
        f"title: {n.title}",
        f"type: {n.type}",
        "categories:",
        *[f'  - "[[{m}]]"' for m in n.maps],
        "tags:",
        f"  - {n.type}",
        f"status: {n.status}",
        f"updated: {n.updated.isoformat()}",
        "source: synthetic",
        "---",
        "",
        f"# {n.title}",
        "",
    ]
    # Summary with the inline links woven in, then filler to reach the word budget.
    links = " ".join(f"[[{t}]]" for t in n.inline[:6])
    summary = _sentence(rng, rng.randint(10, 18))
    if links:
        summary = summary[:-1] + f", alongside {links}."
    rest_links = n.inline[6:]
    body_words = max(0, n.words - 20 - 6 * len(n.relations))
    body = [summary, "", _paragraph(rng, body_words)]
    if rest_links:
        body.append("")
        body.append("See also " + ", ".join(f"[[{t}]]" for t in rest_links) + ".")
    obs = [
        f"- [{rng.choice(OBSERVATION_CATEGORIES)}] {_sentence(rng, rng.randint(5, 12))}"
        for _ in range(rng.randint(2, 4))
    ]
    rels = [f"- {rel} [[{t}]]" for rel, t in n.relations]
    base = [
        "```base",
        "filters:",
        "  and:",
        '    - file.inFolder("03-diary")',
        "    - file.hasLink(this.file)",
        "views:",
        "  - type: table",
        "    name: Diary days",
        "```",
    ]
    parts = [*fm, *body, "", "## Observations", "", *obs, ""]
    if rels:
        parts += ["## Relations", "", *rels, ""]
    parts += ["## Diary", "", *base, ""]
    return "\n".join(parts)


def render_map(rng: random.Random, name: str, featured: list[Note]) -> str:
    lines = [
        "---",
        f"title: {name}",
        "type: map",
        "categories: []",
        "tags:",
        "  - map",
        "updated: 2026-11-22",
        "source: synthetic",
        "---",
        "",
        f"# {name}",
        "",
        _sentence(rng, 12) + " " + ", ".join(f"[[{m.title}]]" for m in featured) + ".",
        "",
        f"## All {name} notes",
        "",
        "```base",
        "filters:",
        "  and:",
        f'    - categories.contains(link("{name}"))',
        "views:",
        "  - type: table",
        f"    name: {name}",
        "    order: [file.name, type, status, updated]",
        "```",
        "",
    ]
    return "\n".join(lines)


def render_diary_day(rng: random.Random, day: dt.date, mentions: list[Note]) -> str:
    links = ", ".join(f"[[{m.title}]]" for m in mentions)
    lines = [
        "---",
        f"title: {day.isoformat()}",
        f"date: {day.isoformat()}",
        f"updated: {day.isoformat()}",
        "source: synthetic",
        "status: complete",
        "---",
        "",
        f"# {day.strftime('%A, %B %d, %Y')}",
        "",
        "## Summary",
        "",
        _sentence(rng, 9)[:-1] + f" with {links}.",
        "",
        "## Timeline",
        "",
        f"- 09:00 — {_sentence(rng, 4)}",
        f"- 18:30 — {_sentence(rng, 4)}",
        "",
    ]
    return "\n".join(lines)


def render_system(rng: random.Random, i: int, mentions: list[Note]) -> str:
    links = ", ".join(f"[[{m.title}]]" for m in mentions)
    return "\n".join(
        [
            "---",
            f"title: System {i:02d}",
            "updated: 2026-11-01",
            "source: synthetic",
            "---",
            "",
            f"# System {i:02d}",
            "",
            _sentence(rng, 14)[:-1] + f"; it relates to {links}.",
            "",
        ]
    )


@dataclass
class Plan:
    notes: list[Note]
    maps: list[str]
    featured: dict[str, list[Note]]  # map name -> members linked from the map's own text
    diary_days: int
    systems: int

    @property
    def edges(self) -> int:
        """Edges in the default graph (knowledge + maps), as GET /api/graph counts them."""
        return sum(len(n.maps) + len(n.inline) + len(n.relations) for n in self.notes) + sum(
            len(f) for f in self.featured.values()
        )


def write_vault(out: Path, plan: Plan, seed: int) -> dict[str, int]:
    rng = random.Random(seed + 1)
    (out / "knowledge").mkdir(parents=True, exist_ok=True)
    (out / "maps").mkdir(parents=True, exist_ok=True)
    counts = {
        "knowledge": 0,
        "maps": 0,
        "diary": 0,
        "systems": 0,
        "edges": plan.edges,
        "diary_edges": 0,
    }
    for n in plan.notes:
        (out / n.path).write_text(render_note(rng, n), encoding="utf-8")
        counts["knowledge"] += 1
    for name in plan.maps:
        text = render_map(rng, name, plan.featured.get(name, []))
        (out / "maps" / f"{name}.md").write_text(text, encoding="utf-8")
        counts["maps"] += 1
    if plan.systems:
        (out / "02-systems").mkdir(parents=True, exist_ok=True)
        for i in range(1, plan.systems + 1):
            mentions = rng.sample(plan.notes, min(4, len(plan.notes)))
            (out / "02-systems" / f"System {i:02d}.md").write_text(
                render_system(rng, i, mentions), encoding="utf-8"
            )
            counts["systems"] += 1
    last = dt.date(2026, 11, 22)
    for k in range(plan.diary_days):
        day = last - dt.timedelta(days=k)
        folder = out / "03-diary" / f"{day.year:04d}" / f"{day.month:02d}"
        folder.mkdir(parents=True, exist_ok=True)
        mentions = rng.sample(plan.notes, min(rng.randint(2, 6), len(plan.notes)))
        (folder / f"{day.isoformat()}.md").write_text(
            render_diary_day(rng, day, mentions), encoding="utf-8"
        )
        counts["diary"] += 1
        counts["diary_edges"] += len(mentions)
    (out / "README.md").write_text(
        "---\ntitle: Perf vault\n---\n\n# Perf vault\n\nGenerated by scripts/make_perf_vault.py "
        f"(seed {seed}). Synthetic text only; nothing here is real.\n",
        encoding="utf-8",
    )
    return counts


def make_plan(
    *, notes: int, edges: int, diary_days: int, maps: int, systems: int, seed: int
) -> Plan:
    rng = random.Random(seed)
    map_names = MAP_NAMES[: max(1, min(maps, len(MAP_NAMES)))]
    planned = plan_notes(rng, notes, map_names)
    featured: dict[str, list[Note]] = {}
    for name in map_names:
        members = [n for n in planned if name in n.maps]
        featured[name] = rng.sample(members, min(5, len(members)))
    plan = Plan(planned, map_names, featured, diary_days, systems)
    plan_edges(rng, planned, edges - plan.edges)
    return plan


def generate(out: Path, **kwargs) -> dict[str, int]:
    plan = make_plan(**kwargs)
    return write_vault(out, plan, kwargs.get("seed", 7))


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--notes", type=int, default=700, help="knowledge notes (default 700)")
    parser.add_argument("--edges", type=int, default=3000, help="edges in the default graph")
    parser.add_argument("--diary-days", type=int, default=2300, help="diary day notes")
    parser.add_argument("--maps", type=int, default=20, help="map notes (max 20)")
    parser.add_argument("--systems", type=int, default=6, help="02-systems notes")
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "perf-vault",
    )
    parser.add_argument("--force", action="store_true", help="write into a non-empty folder")
    args = parser.parse_args(argv[1:])
    out = args.out.expanduser().resolve()
    if out.exists() and any(out.iterdir()) and not args.force:
        print(f"{out} is not empty; pass --force to overwrite files in place")
        return 2
    counts = generate(
        out,
        notes=args.notes,
        edges=args.edges,
        diary_days=args.diary_days,
        maps=args.maps,
        systems=args.systems,
        seed=args.seed,
    )
    print(f"wrote {out}")
    print(
        f"knowledge notes: {counts['knowledge']}, maps: {counts['maps']}, "
        f"systems: {counts['systems']}, diary days: {counts['diary']}"
    )
    print(f"default graph edges: {counts['edges']}; diary edges: {counts['diary_edges']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
