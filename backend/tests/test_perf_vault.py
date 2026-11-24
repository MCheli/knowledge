"""The generated performance vault indexes cleanly and the graph query stays fast on it."""

from __future__ import annotations

import importlib.util
import sqlite3
import sys
import time
from pathlib import Path

import pytest

from app.core.access import ALL_ACCESS, AccessScope
from app.index.builder import build_index
from app.services import queries

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "make_perf_vault.py"


def _load_generator():
    spec = importlib.util.spec_from_file_location("make_perf_vault", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module  # dataclasses on 3.11 look the module up by name
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def perf_index(tmp_path_factory):
    gen = _load_generator()
    vault = tmp_path_factory.mktemp("perf-vault")
    counts = gen.generate(vault, notes=160, edges=640, diary_days=45, maps=12, systems=3, seed=7)
    result = build_index(vault, tmp_path_factory.mktemp("perf-index"))
    conn = sqlite3.connect(result.index_path)
    conn.row_factory = sqlite3.Row
    yield conn, counts, result
    conn.close()


def test_generator_is_deterministic(tmp_path):
    gen = _load_generator()
    a = gen.make_plan(notes=30, edges=120, diary_days=0, maps=5, systems=0, seed=3)
    b = gen.make_plan(notes=30, edges=120, diary_days=0, maps=5, systems=0, seed=3)
    assert [(n.title, n.maps, n.inline, n.relations) for n in a.notes] == [
        (n.title, n.maps, n.inline, n.relations) for n in b.notes
    ]
    assert a.edges == 120
    counts = gen.generate(tmp_path, notes=30, edges=120, diary_days=0, maps=5, systems=0, seed=3)
    assert counts["edges"] == 120
    assert not (tmp_path / "03-diary").exists()


def test_default_graph_has_the_requested_shape(perf_index):
    conn, counts, result = perf_index
    assert result.unresolved == 0  # every generated link resolves
    g = queries.graph(conn, ALL_ACCESS)
    assert len(g["nodes"]) == 160 + 12
    assert len(g["edges"]) == counts["edges"] == 640
    kinds = {e["kind"].split(":")[0] for e in g["edges"]}
    assert kinds == {"inline", "relation", "category"}
    degrees = sorted(n["degree"] for n in g["nodes"])
    assert degrees[0] >= 1 and degrees[-1] > degrees[len(degrees) // 2] * 3  # hubs exist
    sizes = [n["size_words"] for n in g["nodes"] if n["type"] != "map"]
    assert min(sizes) >= 40 and max(sizes) > 300


def test_diary_graph_adds_days_and_their_edges(perf_index):
    conn, counts, _ = perf_index
    g = queries.graph(conn, ALL_ACCESS, graph_scope="all", include_diary=True)
    diary = [n for n in g["nodes"] if n["type"] == "diary"]
    assert len(diary) == 45
    assert len(g["nodes"]) == 160 + 12 + 3 + 45 + 1  # + the vault README
    assert len(g["edges"]) == counts["edges"] + counts["diary_edges"] + 3 * 4


def test_graph_query_is_fast_and_scoped(perf_index):
    conn, _, _ = perf_index
    t0 = time.perf_counter()
    for _ in range(5):
        queries.graph(conn, ALL_ACCESS, graph_scope="all", include_diary=True)
    assert (time.perf_counter() - t0) / 5 < 0.5
    ambient = AccessScope(folders=("knowledge", "maps"), exclude_maps=("Health", "Money"))
    g = queries.graph(conn, ambient)
    ids = {n["id"] for n in g["nodes"]}
    assert "maps/Health.md" not in ids and "maps/People.md" in ids
    assert not any("Health" in n["maps"] or "Money" in n["maps"] for n in g["nodes"])
    assert all(e["source"] in ids and e["target"] in ids for e in g["edges"])
