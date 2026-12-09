"""The editor API against the fake basic-memory: permissions on every write path, the 409
conflict path, templates, appending, and the hand-off/reindex after a save.

Every test restores the scratch vault and the index afterwards, so the reader tests that count
notes keep seeing the fixture vault as it is in the repo.
"""

from __future__ import annotations

import re
import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.services.editor import content_hash
from app.services.queries import escape_snippet
from tests.api.conftest import EDITOR, VIEWER, grant, login
from tests.conftest import FAKE_BASIC_MEMORY_PORT, SCRATCH_VAULT
from tests.fake_basic_memory import FakeBasicMemory

ALICE = "knowledge/Alice Example.md"
TRUCK = "knowledge/Kei Truck.md"
BUDGET = "knowledge/Household Budget.md"
TEMPLATE = "templates/knowledge.md"


@pytest.fixture(scope="module")
def fake(server):
    bm = FakeBasicMemory(SCRATCH_VAULT, "test-project")
    bm.start(FAKE_BASIC_MEMORY_PORT)
    yield bm
    bm.stop()


@pytest.fixture(autouse=True)
def restore_vault(server, fake):
    """Snapshot the vault, run the test, put every file back and rebuild the index."""
    before = {
        p.relative_to(SCRATCH_VAULT).as_posix(): p.read_bytes() for p in SCRATCH_VAULT.rglob("*.md")
    }
    fake.calls.clear()
    yield
    for p in list(SCRATCH_VAULT.rglob("*.md")):
        rel = p.relative_to(SCRATCH_VAULT).as_posix()
        if rel not in before:
            p.unlink()
    for rel, data in before.items():
        file = SCRATCH_VAULT / rel
        if not file.exists() or file.read_bytes() != data:
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
    for folder in sorted((d for d in SCRATCH_VAULT.rglob("*") if d.is_dir()), reverse=True):
        if not any(folder.iterdir()):
            folder.rmdir()
    app.state.watcher.rebuild()


@pytest.fixture
def editor(server, owner):
    client = login(server, EDITOR)
    uid = client.get("/api/me").json()["id"]
    owner.patch(f"/api/users/{uid}", json={"role": "editor"})
    user = next(u for u in owner.get("/api/users").json() if u["id"] == uid)
    for g in user["grants"]:
        owner.delete(f"/api/users/{uid}/grants/{g['id']}")
    client.user_id = uid  # type: ignore[attr-defined]
    yield client
    user = next(u for u in owner.get("/api/users").json() if u["id"] == uid)
    for g in user["grants"]:
        owner.delete(f"/api/users/{uid}/grants/{g['id']}")
    owner.patch(f"/api/users/{uid}", json={"role": "viewer"})


def vault_text(path: str) -> str:
    return (SCRATCH_VAULT / path).read_text(encoding="utf-8")


def raw(client: TestClient, path: str) -> dict:
    resp = client.get(f"/api/notes/{path}/raw")
    assert resp.status_code == 200, resp.text
    return resp.json()


# --- raw -------------------------------------------------------------------


def test_raw_returns_text_hash_and_parts(owner):
    data = raw(owner, ALICE)
    text = vault_text(ALICE)
    assert data["text"] == text
    assert data["hash"] == content_hash(text)
    assert data["front_matter"]["title"] == "Alice Example"
    assert data["front_matter"]["categories"] == ["[[People]]", "[[Family]]"]
    assert data["body"].lstrip().startswith("# Alice Example")
    assert data["can_edit"] is True and data["editor_enabled"] is True
    assert owner.get("/api/notes/knowledge/Nope.md/raw").status_code == 404


def test_raw_is_scoped_and_shows_can_edit(owner, viewer, editor):
    assert viewer.get(f"/api/notes/{ALICE}/raw").status_code == 404
    grant(owner, viewer.user_id, "map", "People")
    assert raw(viewer, ALICE)["can_edit"] is False
    grant(owner, editor.user_id, "map", "Vehicles")
    assert editor.get(f"/api/notes/{ALICE}/raw").status_code == 404
    assert raw(editor, TRUCK)["can_edit"] is True


def test_me_and_note_payload_carry_edit_flags(owner, viewer):
    me = owner.get("/api/me").json()
    assert me["editor_enabled"] is True and me["can_edit"] is True
    assert viewer.get("/api/me").json()["can_edit"] is False
    assert owner.get(f"/api/notes/{ALICE}").json()["can_edit"] is True
    grant(owner, viewer.user_id, "map", "People")
    assert viewer.get(f"/api/notes/{ALICE}").json()["can_edit"] is False
    assert owner.get("/api/diary/2026-11-21").json()["can_edit"] is True


# --- permissions on every write path --------------------------------------------


def _writes(client: TestClient, path: str = ALICE, folder: str = "knowledge"):
    base = client.get(f"/api/notes/{path}/raw").json().get("hash")
    return {
        "save": client.put(f"/api/notes/{path}", json={"body": "# x\n", "base_hash": base}),
        "append": client.post(f"/api/notes/{path}/append", json={"content": "- [note] x"}),
        "create": client.post(
            "/api/notes", json={"folder": folder, "title": "Brand New", "type": "thing"}
        ),
    }


def test_anonymous_and_api_keys_cannot_write(anon, owner, fake):
    for name, resp in _writes(anon).items():
        assert resp.status_code == 401, (name, resp.text)
    key = owner.post("/api/api-keys", json={"name": "k"}).json()
    keyed = TestClient(app, headers={"X-API-Key": key["key"]})
    for name, resp in _writes(keyed).items():
        assert resp.status_code == 403, (name, resp.text)
    owner.delete(f"/api/api-keys/{key['id']}")
    assert fake.calls == []


def test_viewers_never_write(owner, viewer, fake):
    grant(owner, viewer.user_id, "folder", "knowledge")
    for name, resp in _writes(viewer).items():
        assert resp.status_code == 403, (name, resp.text)
        assert resp.json()["detail"]["code"] == "forbidden"
    assert fake.calls == []


def test_editor_writes_only_inside_their_grants(owner, editor, fake):
    # No grants: the note is invisible, so writes are 404 (not 403: nothing is revealed).
    results = _writes(editor, TRUCK)
    assert results["save"].status_code == 404 and results["append"].status_code == 404
    assert results["create"].status_code == 403  # creating in knowledge/ needs a grant there
    assert fake.calls == []

    grant(owner, editor.user_id, "map", "Vehicles")
    # Visible through the Vehicles map, so saving the truck is allowed...
    base = raw(editor, TRUCK)["hash"]
    resp = editor.put(
        f"/api/notes/{TRUCK}", json={"body": "# Kei Truck\n\nnew\n", "base_hash": base}
    )
    assert resp.status_code == 200, resp.text
    # ...but not moving it out of the granted map by changing its categories.
    base = raw(editor, TRUCK)["hash"]
    resp = editor.put(
        f"/api/notes/{TRUCK}",
        json={
            "front_matter": {"title": "Kei Truck", "categories": ["[[People]]"]},
            "base_hash": base,
        },
    )
    assert resp.status_code == 403
    # Alice is in People, not granted.
    assert editor.put(f"/api/notes/{ALICE}", json={"body": "x"}).status_code == 404
    # Creating a note in knowledge/ needs a folder grant, or a granted map in its categories.
    resp = editor.post("/api/notes", json={"folder": "knowledge", "title": "Rusty Van"})
    assert resp.status_code == 403
    resp = editor.post(
        "/api/notes", json={"folder": "knowledge", "title": "Rusty Van", "maps": ["Vehicles"]}
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["front_matter"]["categories"] == ["[[Vehicles]]"]


def test_nobody_edits_templates(owner, fake):
    base = raw(owner, TEMPLATE)["hash"]
    resp = owner.put(f"/api/notes/{TEMPLATE}", json={"body": "x", "base_hash": base})
    assert resp.status_code == 403
    resp = owner.post("/api/notes", json={"folder": "templates", "title": "evil"})
    assert resp.status_code == 403
    assert fake.calls == []


def test_write_paths_refuse_when_editing_is_not_configured(owner, fake, monkeypatch):
    monkeypatch.setattr(settings, "BASIC_MEMORY_URL", None)
    assert owner.get("/api/me").json()["editor_enabled"] is False
    for name, resp in _writes(owner).items():
        assert resp.status_code == 503, (name, resp.text)
        assert resp.json()["detail"]["code"] == "not_configured"
    assert fake.calls == []


# --- saving ------------------------------------------------------------------------


def test_owner_saves_body_and_front_matter_through_basic_memory(owner, fake):
    before = raw(owner, ALICE)
    fm = dict(before["front_matter"])
    fm["status"] = "past"
    fm["tags"] = ["person", "area/family", "edited"]
    body = before["body"].replace("Prefers tea to coffee", "Prefers coffee to tea")
    resp = owner.put(
        f"/api/notes/{ALICE}", json={"front_matter": fm, "body": body, "base_hash": before["hash"]}
    )
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert fake.calls == [("bm_write", {"identifier": ALICE, "overwrite": True})]
    assert data["settled"] is True and data["created"] is False
    assert data["basic_memory"]["action"] == "updated"
    assert data["basic_memory"]["checksum"]
    # The file on disk is what basic-memory wrote (permalink added, YAML re-serialised).
    on_disk = vault_text(ALICE)
    assert data["text"] == on_disk and data["hash"] == content_hash(on_disk)
    assert data["front_matter"]["permalink"] == "knowledge/alice-example"
    assert data["front_matter"]["status"] == "past"
    assert "Prefers coffee to tea" in on_disk
    # The index was rebuilt: the reader sees the new status and tag.
    note = owner.get(f"/api/notes/{ALICE}").json()
    assert note["status"] == "past" and "edited" in note["tags"]
    assert "coffee to tea" in str(note["observations"])


def test_save_whole_text_and_unchanged_save_is_a_noop(owner, fake):
    before = raw(owner, TRUCK)
    resp = owner.put(
        f"/api/notes/{TRUCK}", json={"text": before["text"], "base_hash": before["hash"]}
    )
    assert resp.status_code == 200
    assert resp.json()["unchanged"] is True and fake.calls == []
    text = before["text"].replace("A tiny Japanese pickup", "A tiny Japanese pickup truck")
    resp = owner.put(f"/api/notes/{TRUCK}", json={"text": text, "base_hash": before["hash"]})
    assert resp.status_code == 200, resp.text
    assert "pickup truck" in vault_text(TRUCK)


def test_unchanged_front_matter_keeps_its_original_yaml(owner):
    """compose() reuses the YAML text when the parsed front matter is unchanged."""
    from app.services.editor import compose, raw_from_text

    original = raw_from_text("x.md", '---\ntitle: X\ncategories:\n  - "[[Map]]"\n---\n\nbody\n')
    same = compose(dict(original.front_matter), "body\n", original)
    assert same == original.text
    changed = compose({**original.front_matter, "status": "active"}, "body\n", original)
    assert "status: active" in changed and changed.startswith("---\ntitle: X\n")


def test_conflict_returns_409_with_the_current_text(owner, fake):
    before = raw(owner, ALICE)
    # Someone else (another editor, another session) changes the file after we loaded it.
    file = SCRATCH_VAULT / ALICE
    theirs = before["text"].replace("Alice is the narrator's sister", "Alice is my sister")
    file.write_text(theirs, encoding="utf-8")
    resp = owner.put(
        f"/api/notes/{ALICE}",
        json={"body": before["body"] + "\nmine\n", "base_hash": before["hash"]},
    )
    assert resp.status_code == 409, resp.text
    detail = resp.json()["detail"]
    assert detail["code"] == "conflict"
    assert detail["current"]["text"] == theirs
    assert detail["current"]["hash"] == content_hash(theirs)
    assert fake.calls == []  # nothing was written
    # Appending with a stale hash conflicts the same way; without a hash it goes through.
    resp = owner.post(
        f"/api/notes/{ALICE}/append", json={"content": "x", "base_hash": before["hash"]}
    )
    assert resp.status_code == 409
    # Retrying with the current hash succeeds (the UI's "use theirs / keep mine" path).
    resp = owner.put(
        f"/api/notes/{ALICE}",
        json={"body": before["body"] + "\nmerged\n", "base_hash": detail["current"]["hash"]},
    )
    assert resp.status_code == 200, resp.text
    assert "merged" in vault_text(ALICE)


def test_basic_memory_refusals_map_to_http_statuses(owner, fake, monkeypatch):
    # The fake only knows project "test-project": a wrong project is NOT_FOUND -> 404.
    monkeypatch.setattr(settings, "BASIC_MEMORY_PROJECT", "other")
    base = raw(owner, ALICE)["hash"]
    resp = owner.put(f"/api/notes/{ALICE}", json={"body": "# x\n", "base_hash": base})
    assert resp.status_code == 404
    assert resp.json()["detail"]["source"] == "basic-memory"
    monkeypatch.setattr(settings, "BASIC_MEMORY_PROJECT", "test-project")
    # An unreachable server is 503.
    monkeypatch.setattr(settings, "BASIC_MEMORY_URL", "http://127.0.0.1:9/mcp")
    monkeypatch.setattr(settings, "BASIC_MEMORY_TIMEOUT_SECONDS", 2.0)
    resp = owner.put(f"/api/notes/{ALICE}", json={"body": "# x\n", "base_hash": base})
    assert resp.status_code == 503
    assert resp.json()["detail"]["code"] == "unavailable"


# --- creating -------------------------------------------------------------------


def test_create_fills_the_folder_template(owner, fake):
    resp = owner.post(
        "/api/notes",
        json={
            "folder": "knowledge",
            "title": "Rusty Van",
            "type": "thing",
            "maps": ["Vehicles"],
            "front_matter": {"model": "Ford Transit"},
        },
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["path"] == "knowledge/Rusty Van.md" and data["created"] is True
    assert data["template"] == TEMPLATE
    assert fake.calls == [
        ("bm_write", {"identifier": "knowledge/Rusty Van.md", "overwrite": False})
    ]
    fm = data["front_matter"]
    assert fm["title"] == "Rusty Van" and fm["type"] == "thing"
    assert fm["categories"] == ["[[Vehicles]]"] and fm["tags"] == ["thing"]
    assert fm["aliases"] == [] and fm["status"] == "active" and fm["source"] == "ai-compiled"
    assert fm["model"] == "Ford Transit" and fm["permalink"] == "knowledge/rusty-van"
    assert len(fm["updated"]) == 10
    body = data["body"]
    assert body.lstrip().startswith("# Rusty Van")
    assert "## Observations" in body and "- [category] fact" not in body
    assert "- related_to [[Target]]" not in body and "```base" in body
    # Indexed and visible to the reader; the map table picks it up.
    note = owner.get("/api/notes/knowledge/Rusty Van.md").json()
    assert note["type"] == "thing" and note["maps"] == ["Vehicles"]
    rows = {r["title"] for r in owner.get("/api/maps/Vehicles").json()["table"]["rows"]}
    assert "Rusty Van" in rows
    # Creating it again is a 409 before basic-memory is asked.
    fake.calls.clear()
    resp = owner.post("/api/notes", json={"folder": "knowledge", "title": "Rusty Van"})
    assert resp.status_code == 409 and resp.json()["detail"]["code"] == "already_exists"
    assert fake.calls == []


def test_create_without_a_template_and_with_a_body(owner):
    resp = owner.post(
        "/api/notes",
        json={"folder": "02-systems", "title": "Backups", "body": "# Backups\n\nNightly.\n"},
    )
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["template"] is None
    assert data["front_matter"]["title"] == "Backups" and "type" not in data["front_matter"]
    assert data["body"].strip() == "# Backups\n\nNightly."
    assert owner.get("/api/notes/02-systems/Backups.md").json()["type"] == "system"


def test_search_snippets_escape_a_notes_own_markup(owner):
    """The snippet is rendered as HTML (for <mark>). The indexer strips tags before the text is
    indexed; whatever is left (&, a lone <) must arrive escaped, so an editor cannot plant
    markup in everyone's search results and the <mark> pair is the only HTML in a snippet."""
    body = (
        "# Markup\n\n"
        '<img src=x onerror="alert(1)"> The quokkaberry jam & <b>recipe</b> notes, 3 < 5.\n'
    )
    resp = owner.post("/api/notes", json={"folder": "knowledge", "title": "Markup", "body": body})
    assert resp.status_code == 201, resp.text
    results = owner.get("/api/search?q=quokkaberry").json()["results"]
    hit = next(r for r in results if r["path"] == "knowledge/Markup.md")
    snippet = hit["snippet"]
    assert "<mark>quokkaberry</mark>" in snippet
    assert "jam &amp; recipe" in snippet and "3 &lt; 5" in snippet
    assert "<img" not in snippet and "onerror" not in snippet
    # Nothing but the <mark> pair is left as a tag.
    assert set(re.findall(r"</?[a-zA-Z][^>]*>", snippet)) == {"<mark>", "</mark>"}
    # The escaping itself, with FTS5's raw markers around the match.
    assert escape_snippet("\x02x\x03 <b>&\"'") == "<mark>x</mark> &lt;b&gt;&amp;\"'"
    assert escape_snippet(None) is None


def test_create_rejects_bad_paths(owner, fake):
    for payload in (
        {"folder": "../etc", "title": "passwd"},
        {"folder": "knowledge", "title": "a/b"},
        {"folder": "knowledge", "title": ".hidden"},
        {"folder": ".obsidian", "title": "x"},
    ):
        resp = owner.post("/api/notes", json=payload)
        assert resp.status_code == 422, (payload, resp.text)
    assert fake.calls == []


def test_already_exists_from_basic_memory_is_409(owner, fake):
    """A race: the file appears between our check and bm_write. The fake answers ALREADY_EXISTS."""
    # Make the fake think the file exists by writing it directly (simulating another writer).
    target = SCRATCH_VAULT / "knowledge" / "Racy.md"
    target.write_text("---\ntitle: Racy\n---\n", encoding="utf-8")
    from app.services import editor as editor_service

    real_read_raw = editor_service.read_raw
    try:
        editor_service.read_raw = lambda path: (
            None if path.endswith("Racy.md") else real_read_raw(path)
        )
        import app.routers.editor as editor_router

        editor_router.read_raw = editor_service.read_raw
        resp = owner.post("/api/notes", json={"folder": "knowledge", "title": "Racy"})
    finally:
        editor_service.read_raw = real_read_raw
        editor_router.read_raw = real_read_raw
    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"]["code"] == "already_exists"
    assert resp.json()["detail"]["source"] == "basic-memory"


# --- appending --------------------------------------------------------------------


def test_append_to_note_and_to_a_section(owner, fake):
    resp = owner.post(f"/api/notes/{ALICE}/append", json={"content": "Appended at the end."})
    assert resp.status_code == 200, resp.text
    assert fake.calls[-1] == (
        "bm_edit",
        {"identifier": ALICE, "command": "append", "section": None},
    )
    assert vault_text(ALICE).rstrip().endswith("Appended at the end.")

    resp = owner.post(
        f"/api/notes/{ALICE}/append",
        json={"content": "- [preference] Likes rain", "section": "Observations"},
    )
    assert resp.status_code == 200, resp.text
    assert fake.calls[-1] == (
        "bm_edit",
        {"identifier": ALICE, "command": "replace_section", "section": "Observations"},
    )
    text = vault_text(ALICE)
    obs_start = text.index("## Observations")
    rel_start = text.index("## Relations")
    section = text[obs_start:rel_start]
    assert "- [fact] Lives on Maple Street" in section  # existing lines kept
    assert section.rstrip().endswith("- [preference] Likes rain")  # new line last
    assert "- family_of [[Sam Example]]" in text[rel_start:]  # the next section is intact
    obs = {
        o["category"]: o["items"] for o in owner.get(f"/api/notes/{ALICE}").json()["observations"]
    }
    assert "Likes rain" in obs["preference"]

    resp = owner.post(f"/api/notes/{ALICE}/append", json={"content": "x", "section": "Nope"})
    assert resp.status_code == 422 and resp.json()["detail"]["code"] == "no_such_section"


# --- editor config -----------------------------------------------------------------


def test_editor_config(owner, viewer, editor):
    cfg = owner.get("/api/editor/config").json()
    assert cfg["enabled"] is True and cfg["can_edit"] is True
    assert "knowledge" in cfg["folders"] and "templates" not in cfg["folders"]
    assert [t["name"] for t in cfg["templates"]] == ["knowledge"]
    assert "person" in cfg["types"] and "diary" not in cfg["types"]
    assert "Vehicles" in cfg["maps"]
    v = viewer.get("/api/editor/config").json()
    assert v["can_edit"] is False and v["folders"] == [] and v["templates"] == []
    grant(owner, editor.user_id, "folder", "03-diary/2026")
    grant(owner, editor.user_id, "map", "Vehicles")
    e = editor.get("/api/editor/config").json()
    assert e["can_edit"] is True and e["folders"] == ["03-diary/2026"] and e["maps"] == ["Vehicles"]


# --- access requests -------------------------------------------------------------------


def test_owner_approves_or_dismisses_access_requests(owner, server):
    requester = login(server, VIEWER)
    uid = requester.get("/api/me").json()["id"]
    owner.patch(f"/api/users/{uid}", json={"role": "viewer"})
    r1 = requester.post("/api/access-requests", json={"message": "please"}).json()
    r2 = requester.post("/api/access-requests", json={"message": "again"}).json()
    assert (
        requester.post(
            f"/api/access-requests/{r1['id']}/approve",
            json={"kind": "folder", "value": "knowledge"},
        ).status_code
        == 403
    )

    resp = owner.post(
        f"/api/access-requests/{r1['id']}/approve", json={"kind": "folder", "value": "knowledge/"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "approved"
    me = requester.get("/api/me").json()
    assert me["role"] == "editor" and me["can_edit"] is True
    assert me["scope"]["folders"] == ["knowledge"]
    assert requester.get(f"/api/notes/{ALICE}").json()["can_edit"] is True

    resp = owner.post(f"/api/access-requests/{r2['id']}/dismiss")
    assert resp.status_code == 200 and resp.json()["status"] == "dismissed"
    statuses = {r["id"]: r["status"] for r in owner.get("/api/access-requests").json()}
    assert statuses[r1["id"]] == "approved" and statuses[r2["id"]] == "dismissed"
    assert owner.post("/api/access-requests/99999/approve", json={"value": "x"}).status_code == 404

    # Put the viewer back the way the other tests expect.
    owner.patch(f"/api/users/{uid}", json={"role": "viewer"})
    user = next(u for u in owner.get("/api/users").json() if u["id"] == uid)
    for g in user["grants"]:
        owner.delete(f"/api/users/{uid}/grants/{g['id']}")
    shutil.rmtree(Path(settings.data_dir) / "nothing", ignore_errors=True)
