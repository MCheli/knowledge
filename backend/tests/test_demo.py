"""The public demo: the generated vault, the write guard, the fail-closed checks, the sandbox
writer, and one full demo-mode run of the app in a fresh interpreter (settings are read at
import, so demo mode can't be switched on inside this test session's app)."""

from __future__ import annotations

import asyncio
import datetime as dt
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from app.config import settings
from app.demo import (
    DEMO_MARKER,
    SandboxWriter,
    check_demo_settings,
    check_demo_vault,
    write_allowed,
)
from app.index.builder import build_index
from app.services.basic_memory import BasicMemoryError
from app.services.demo_seed import reset_demo, write_vault

BACKEND = Path(__file__).resolve().parents[1]
TODAY = dt.date(2026, 11, 28)


@pytest.fixture
def demo_vault(tmp_path):
    vault = tmp_path / "vault"
    write_vault(vault, TODAY)
    return vault


# --- the generated vault --------------------------------------------------------------------


def test_vault_has_the_real_shape(demo_vault):
    assert (demo_vault / DEMO_MARKER).is_file()
    for rel in (
        "knowledge/Wren Okafor.md",
        "maps/Index.md",
        "maps/People.md",
        "01-about-me/Claudius Banks.md",
        "02-systems/Backups.md",
        "templates/knowledge.md",
        "03-diary/2026/11/_month-summary.md",
        "03-diary/2026/_year-summary.md",
        "03-diary/2026/11/2026-11-26.md",  # Thanksgiving
    ):
        assert (demo_vault / rel).is_file(), rel
    days = list((demo_vault / "03-diary").glob("*/*/????-??-??.md"))
    assert 60 <= len(days) <= 75
    assert all(d.stem < TODAY.isoformat() for d in days)  # nothing from today or later
    assert "[[Thanksgiving]]" in (demo_vault / "03-diary/2026/11/2026-11-26.md").read_text()


def test_every_wikilink_resolves(demo_vault, tmp_path):
    import sqlite3

    result = build_index(demo_vault, tmp_path / "data")
    assert result.notes > 100
    conn = sqlite3.connect(result.index_path)
    broken = conn.execute(
        "SELECT source, target_raw FROM links WHERE target IS NULL AND source NOT LIKE 'templates/%'"
    ).fetchall()
    conn.close()
    assert broken == []  # only the template's placeholders ([[Map]], [[Target]]) don't resolve


def test_same_day_same_vault(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    write_vault(a, TODAY)
    write_vault(b, TODAY)
    files = sorted(p.relative_to(a) for p in a.rglob("*") if p.is_file())
    assert files == sorted(p.relative_to(b) for p in b.rglob("*") if p.is_file())
    assert all((a / f).read_bytes() == (b / f).read_bytes() for f in files)


def test_diary_follows_the_calendar(tmp_path):
    summer = tmp_path / "summer"
    write_vault(summer, dt.date(2026, 7, 20))
    assert "Fourth of July" in (summer / "03-diary/2026/07/2026-07-04.md").read_text()


def test_nothing_mentions_the_real_owner(demo_vault):
    for file in demo_vault.rglob("*.md"):
        text = file.read_text()
        assert "Mark" not in text.replace("Marcus", ""), file
        assert "markcheli" not in text, file


# --- the write guard --------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("method", "path", "allowed"),
    [
        ("GET", "/api/users", True),
        ("POST", "/api/auth/demo", True),
        ("POST", "/api/auth/logout", True),
        ("POST", "/api/notes", True),
        ("PUT", "/api/notes/knowledge/Wren Okafor.md", True),
        ("POST", "/api/notes/knowledge/Wren Okafor.md/append", True),
        ("PUT", "/api/graph/layout", True),
        ("POST", "/api/auth/dev-login", False),
        ("POST", "/api/api-keys", False),
        ("DELETE", "/api/api-keys/1", False),
        ("POST", "/api/users/allowlist", False),
        ("PATCH", "/api/users/1", False),
        ("POST", "/api/users/1/grants", False),
        ("PUT", "/api/settings/ambient-scope", False),
        ("POST", "/api/access-requests", False),
        ("POST", "/api/admin/rebuild", False),
        ("DELETE", "/api/notes/knowledge/Wren Okafor.md", False),
        ("POST", "/api/notes/knowledge/Wren Okafor.md", False),
    ],
)
def test_write_allowed(method, path, allowed):
    assert write_allowed(method, path) is allowed


# --- fail closed --------------------------------------------------------------------------------


@pytest.fixture
def demo_settings(monkeypatch, tmp_path):
    """The shared settings object, switched to a valid demo configuration."""
    values = {
        "DEMO_MODE": True,
        "GOOGLE_CLIENT_ID": None,
        "GOOGLE_CLIENT_SECRET": None,
        "DEV_LOGIN": False,
        "OWNER_EMAIL": None,
        "ALLOWED_EMAILS": "",
        "BASIC_MEMORY_URL": None,
        "RAW_DIR": None,
        "RAW_WORK_DIR": None,
        "DATA_DIR": str(tmp_path / "data"),
        "VAULT_PATH": str(tmp_path / "data" / "vault"),
    }
    for key, value in values.items():
        monkeypatch.setattr(settings, key, value)
    return settings


def test_demo_settings_pass(demo_settings):
    check_demo_settings()
    assert demo_settings.owner_email == "claudius@knowledge.dev"
    assert demo_settings.editor_enabled


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("GOOGLE_CLIENT_ID", "x.apps.googleusercontent.com"),
        ("DEV_LOGIN", True),
        ("OWNER_EMAIL", "someone@example.com"),
        ("ALLOWED_EMAILS", "someone@example.com"),
        ("BASIC_MEMORY_URL", "http://basic-memory:8000/mcp"),
        ("RAW_DIR", "/raw"),
        ("RAW_WORK_DIR", "/raw-work"),
        ("VAULT_PATH", "/vault"),
        ("DEMO_USER_EMAIL", "claudius@example.com"),
    ],
)
def test_demo_settings_refuse(demo_settings, monkeypatch, key, value):
    monkeypatch.setattr(settings, key, value)
    with pytest.raises(RuntimeError, match="demo mode refuses"):
        check_demo_settings()


def test_reset_refuses_a_vault_it_did_not_write(demo_settings):
    vault = demo_settings.vault_path
    vault.mkdir(parents=True)
    (vault / "Real note.md").write_text("# Not generated\n")
    with pytest.raises(SystemExit, match="not a generated demo vault"):
        reset_demo(TODAY)
    assert (vault / "Real note.md").is_file()


def test_reset_rebuilds_and_forgets(demo_settings):
    reset_demo(TODAY)
    vault = demo_settings.vault_path
    (vault / "knowledge" / "Visitor note.md").write_text("# Scribbles\n")
    (demo_settings.data_dir / "app.sqlite").write_text("x")
    reset_demo(TODAY)
    assert not (vault / "knowledge" / "Visitor note.md").exists()
    assert not (demo_settings.data_dir / "app.sqlite").exists()
    assert (vault / "knowledge" / "Wren Okafor.md").is_file()


def test_reset_needs_demo_mode(demo_settings, monkeypatch):
    monkeypatch.setattr(settings, "DEMO_MODE", False)
    with pytest.raises(SystemExit, match="DEMO_MODE"):
        reset_demo(TODAY)


# --- the sandbox writer -------------------------------------------------------------------------


def test_writer_needs_the_marker(tmp_path):
    (tmp_path / "x.md").write_text("# x\n")
    with pytest.raises(RuntimeError, match=DEMO_MARKER):
        check_demo_vault(tmp_path)
    with pytest.raises(RuntimeError):
        asyncio.run(SandboxWriter(tmp_path).write_note("x.md", "# y\n", overwrite=True))
    assert (tmp_path / "x.md").read_text() == "# x\n"


def test_writer_writes_edits_and_bounds(demo_vault, monkeypatch):
    w = SandboxWriter(demo_vault)
    run = asyncio.run
    run(w.write_note("knowledge/New Thing.md", "# New Thing\n\n## Log\n\n- one\n", overwrite=False))
    with pytest.raises(BasicMemoryError) as exc:
        run(w.write_note("knowledge/New Thing.md", "# again\n", overwrite=False))
    assert exc.value.code == "ALREADY_EXISTS"
    run(
        w.edit_note(
            "knowledge/New Thing.md",
            "replace_section",
            content="- one\n- two",
            section="Log",
            replace_subsections=False,
        )
    )
    run(w.edit_note("knowledge/New Thing.md", "append", content="Tail line"))
    text = (demo_vault / "knowledge" / "New Thing.md").read_text()
    assert "- two" in text and text.rstrip().endswith("Tail line")
    with pytest.raises(BasicMemoryError) as exc:
        run(w.write_note("../escape.md", "# no\n", overwrite=True))
    assert exc.value.code == "INVALID_ARGUMENTS"
    assert not (demo_vault.parent / "escape.md").exists()
    with pytest.raises(BasicMemoryError, match="100 KB"):
        run(w.write_note("knowledge/Big.md", "x" * 100_001, overwrite=False))
    monkeypatch.setattr("app.demo.MAX_NOTES", 5)
    with pytest.raises(BasicMemoryError, match="full for today"):
        run(w.write_note("knowledge/One More.md", "# one more\n", overwrite=False))


# --- the whole app in demo mode -------------------------------------------------------------------

_DEMO_RUN = textwrap.dedent("""
    import json, subprocess, sys
    subprocess.run([sys.executable, "-m", "app.services.demo_seed", "--reset"], check=True)
    from fastapi.testclient import TestClient
    from app.main import app
    out = {}
    with TestClient(app) as c:
        out["config"] = c.get("/api/auth/config").json()
        out["anon_me"] = c.get("/api/me").status_code
        out["dev_login"] = c.post("/api/auth/dev-login", json={"email": "a@b.co"}).status_code
        r = c.post("/api/auth/demo")
        out["demo_login"] = r.status_code
        me = c.get("/api/me").json()
        out["me"] = {k: me[k] for k in ("email", "role", "editor_enabled", "can_edit",
                                         "raw_enabled", "demo_mode")}
        out["search"] = len(c.get("/api/search", params={"q": "sourdough"}).json()["results"])
        p = "knowledge/Wren Okafor.md"
        raw = c.get(f"/api/notes/{p}/raw").json()
        saved = c.put(f"/api/notes/{p}", json={"body": raw["body"] + "\\nEdited in the demo.\\n",
                                                "base_hash": raw["hash"]})
        out["save"] = saved.status_code
        out["saved_settled"] = saved.json().get("settled")
        new = c.post("/api/notes", json={"folder": "knowledge", "title": "Visitor Note",
                                          "type": "topic", "maps": ["Hobbies"]})
        out["create"] = new.status_code
        app_ = c.post(f"/api/notes/{p}/append", json={"content": "- [fact] Appended"})
        out["append"] = app_.status_code
        out["found_edit"] = len(c.get("/api/search", params={"q": "Edited demo"}).json()["results"])
        out["api_key"] = c.post("/api/api-keys", json={"name": "x"}).status_code
        out["allowlist"] = c.post("/api/users/allowlist", json={"email": "x@y.co"}).status_code
        out["raw"] = c.get("/api/raw/list").status_code
    print("RESULT " + json.dumps(out))
    """)


def _demo_env(tmp_path: Path, **extra: str) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if not k.startswith("KNOWLEDGE_")}
    env.update(
        KNOWLEDGE_ENV="production",
        KNOWLEDGE_DEMO_MODE="true",
        KNOWLEDGE_DATA_DIR=str(tmp_path / "data"),
        KNOWLEDGE_VAULT_PATH=str(tmp_path / "data" / "vault"),
        KNOWLEDGE_WATCH="false",
        KNOWLEDGE_SAVE_SETTLE_SECONDS="1",
        KNOWLEDGE_JWT_SECRET="demo-test-secret-0123456789abcdef0123456789",
        KNOWLEDGE_API_KEY_PEPPER="demo-test-pepper-0123456789abcdef0123456789",
        KNOWLEDGE_STATIC_DIR=str(tmp_path / "no-static"),
    )
    env.update(extra)
    return env


def _run(tmp_path: Path, script: str, **extra: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-c", script],
        cwd=BACKEND,
        env=_demo_env(tmp_path, **extra),
        capture_output=True,
        text=True,
        timeout=120,
    )


def test_demo_mode_end_to_end(tmp_path):
    proc = _run(tmp_path, _DEMO_RUN)
    assert proc.returncode == 0, proc.stderr[-3000:]
    line = next(x for x in proc.stdout.splitlines() if x.startswith("RESULT "))
    out = json.loads(line[len("RESULT ") :])
    assert out["config"]["demo_mode"] is True
    assert out["config"]["google_configured"] is False
    assert out["anon_me"] == 401
    assert out["dev_login"] == 403  # refused by the guard before the route
    assert out["demo_login"] == 200
    assert out["me"] == {
        "email": "claudius@knowledge.dev",
        "role": "owner",
        "editor_enabled": True,
        "can_edit": True,
        "raw_enabled": False,
        "demo_mode": True,
    }
    assert out["search"] > 0
    assert (out["save"], out["create"], out["append"]) == (200, 201, 200)
    assert out["saved_settled"] is True
    assert out["found_edit"] >= 1
    assert (out["api_key"], out["allowlist"]) == (403, 403)
    assert out["raw"] == 404
    vault = tmp_path / "data" / "vault"
    assert "Edited in the demo." in (vault / "knowledge" / "Wren Okafor.md").read_text()
    assert (vault / "knowledge" / "Visitor Note.md").is_file()


@pytest.mark.parametrize(
    "extra",
    [
        {"KNOWLEDGE_BASIC_MEMORY_URL": "http://basic-memory:8000/mcp"},
        {"KNOWLEDGE_GOOGLE_CLIENT_ID": "x", "KNOWLEDGE_GOOGLE_CLIENT_SECRET": "y"},
        {"KNOWLEDGE_OWNER_EMAIL": "someone@example.com"},
    ],
)
def test_demo_mode_refuses_to_start(tmp_path, extra):
    script = "from fastapi.testclient import TestClient\nfrom app.main import app\n"
    script += "with TestClient(app):\n    pass\n"
    (tmp_path / "data" / "vault").mkdir(parents=True)
    (tmp_path / "data" / "vault" / DEMO_MARKER).write_text("x")
    proc = _run(tmp_path, script, **extra)
    assert proc.returncode != 0
    assert "demo mode refuses to start" in proc.stderr


def test_demo_mode_refuses_an_unmarked_vault(tmp_path):
    script = "from fastapi.testclient import TestClient\nfrom app.main import app\n"
    script += "with TestClient(app):\n    pass\n"
    (tmp_path / "data" / "vault").mkdir(parents=True)
    (tmp_path / "data" / "vault" / "Real.md").write_text("# real\n")
    proc = _run(tmp_path, script)
    assert proc.returncode != 0
    assert DEMO_MARKER in proc.stderr
