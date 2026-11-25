"""The Raw area: owner only, read-only, never outside the root, never indexed.

The fixture raw folder (tests/fixtures/raw, copied to a scratch dir by tests/conftest.py) holds
made-up transcript lines only.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app
from app.services.raw import parse_transcript
from tests.api.conftest import EDITOR, VIEWER, grant, login

# One request per raw endpoint; every one must be 404 for anyone but the owner.
RAW_REQUESTS = [
    ("/api/raw/list", {}),
    ("/api/raw/list", {"path": "house-transcripts"}),
    ("/api/raw/file", {"path": "notes/readme.txt"}),
    ("/api/raw/list", {"path": "notes/readme.txt"}),  # a file link: /raw?path=<file>
    ("/api/raw/list", {"path": "one-off/2026-11-20 tea & toast #2+jam.md"}),
    ("/api/raw/download", {"path": "notes/readme.txt"}),
    ("/api/raw/transcripts/calendar", {}),
    ("/api/raw/transcripts/2026-11-20", {}),
    ("/api/raw/search", {"q": "kettle"}),
    ("/api/raw/list", {"path": "work-laptop"}),
    ("/api/raw/list", {"path": "work-laptop/dumps"}),
    ("/api/raw/file", {"path": "work-laptop/2026-11-22.md"}),
    ("/api/raw/list", {"path": "work-laptop/2026-11-22.md"}),
    ("/api/raw/download", {"path": "work-laptop/2026-11-22.md"}),
    ("/api/raw/search", {"q": "marmalade", "path": "work-laptop"}),
    ("/api/raw/search", {"q": "marmalade"}),
    ("/api/raw/search", {"q": ""}),  # bad parameters must not answer 422 to a stranger
]
MARKER = "quokkafeather"  # appears in raw fixtures only, never in the vault
# The made-up raw/work-laptop folder, which the mounted work root replaces.
SHADOWED_MARKER = "lanternfish"
# The made-up mounted work root (tests/fixtures/raw-work, KNOWLEDGE_RAW_WORK_DIR).
WORK_MARKER = "marmalade"


def assert_all_hidden(client: TestClient) -> None:
    for url, params in RAW_REQUESTS:
        resp = client.get(url, params=params)
        assert resp.status_code == 404, (url, params, resp.status_code)
        assert resp.json() == {"detail": "Not found"}
    me = client.get("/api/me")
    if me.status_code == 200:
        assert me.json()["raw_enabled"] is False


@pytest.fixture
def editor(server, owner):
    client = login(server, EDITOR)
    uid = client.get("/api/me").json()["id"]
    owner.patch(f"/api/users/{uid}", json={"role": "editor"})
    grant(owner, uid, "folder", "knowledge")
    yield client
    user = next(u for u in owner.get("/api/users").json() if u["id"] == uid)
    for g in user["grants"]:
        owner.delete(f"/api/users/{uid}/grants/{g['id']}")
    owner.patch(f"/api/users/{uid}", json={"role": "viewer"})


@pytest.fixture
def ambient_key(owner):
    resp = owner.post("/api/api-keys", json={"name": "raw test kiosk"})
    assert resp.status_code == 201, resp.text
    data = resp.json()
    yield data["key"]
    owner.delete(f"/api/api-keys/{data['id']}")


# --- access -----------------------------------------------------------------------


def test_owner_sees_the_raw_area(owner):
    assert owner.get("/api/me").json()["raw_enabled"] is True
    for url, params in RAW_REQUESTS[:-1]:
        assert owner.get(url, params=params).status_code == 200, url


def test_viewer_gets_404_everywhere(viewer, owner):
    grant(owner, viewer.user_id, "folder", "knowledge")  # even with a grant
    assert_all_hidden(viewer)


def test_editor_gets_404_everywhere(editor):
    assert editor.get("/api/me").json()["role"] == "editor"
    assert_all_hidden(editor)


def test_access_request_user_gets_404_everywhere(server, owner):
    requester = login(server, VIEWER)
    resp = requester.post("/api/access-requests", json={"message": "may I see raw files?"})
    assert resp.status_code in (200, 201), resp.text
    assert_all_hidden(requester)


def test_ambient_key_gets_404_everywhere(ambient_key):
    keyed = TestClient(app, headers={"X-API-Key": ambient_key})
    assert keyed.get("/api/me").status_code == 200
    assert_all_hidden(keyed)


def test_owners_api_key_is_not_the_owner(ambient_key, owner):
    """A key acts for the owner's user but is never the owner's session, even with the cookie."""
    owner.headers["X-API-Key"] = ambient_key
    try:
        assert owner.get("/api/raw/list").status_code == 404
    finally:
        del owner.headers["X-API-Key"]


def test_anonymous_and_bad_keys_get_404(anon):
    assert_all_hidden(anon)
    assert_all_hidden(TestClient(app, headers={"X-API-Key": "kn_not_a_real_key"}))


def test_unset_or_missing_raw_dir_hides_the_area(owner, monkeypatch):
    monkeypatch.setattr(settings, "RAW_DIR", None)
    assert_all_hidden(owner)
    monkeypatch.setattr(settings, "RAW_DIR", "/definitely/not/here")
    assert_all_hidden(owner)


def test_there_are_no_write_endpoints(owner):
    for method in ("post", "put", "patch", "delete"):
        resp = getattr(owner, method)("/api/raw/file", params={"path": "notes/readme.txt"})
        assert resp.status_code in (404, 405), (method, resp.status_code)
    assert not [
        r
        for r in app.routes
        if getattr(r, "path", "").startswith("/api/raw") and (r.methods - {"GET", "HEAD"})
    ]


# --- work-laptop ------------------------------------------------------------------


def test_mounted_work_root_is_a_top_level_folder(owner):
    top = owner.get("/api/raw/list").json()["entries"]
    names = [e["name"] for e in top]
    assert {"house-transcripts", "notes", "work-laptop"} <= set(names)
    assert names.count("work-laptop") == 1
    entry = next(e for e in top if e["name"] == "work-laptop")
    assert entry == {**entry, "path": "work-laptop", "kind": "dir", "size": None}
    listing = owner.get("/api/raw/list", params={"path": "work-laptop"}).json()
    assert [e["name"] for e in listing["entries"]] == ["dumps", "2026-11-22.md", "inside.md"]
    assert listing["breadcrumbs"] == [
        {"name": "Raw", "path": ""},
        {"name": "work-laptop", "path": "work-laptop"},
    ]
    dumps = owner.get("/api/raw/list", params={"path": "work-laptop/dumps"}).json()
    assert [e["path"] for e in dumps["entries"]] == ["work-laptop/dumps/summary.txt"]


def test_mounted_work_root_is_viewed_and_downloaded(owner):
    data = owner.get("/api/raw/file", params={"path": "work-laptop/2026-11-22.md"}).json()
    assert data["path"] == "work-laptop/2026-11-22.md" and WORK_MARKER in data["content"]
    assert data["breadcrumbs"][-1] == {"name": "2026-11-22.md", "path": "work-laptop/2026-11-22.md"}
    inside = owner.get("/api/raw/file", params={"path": "work-laptop/inside.md"}).json()
    assert inside["path"] == "work-laptop/dumps/summary.txt"  # a symlink inside the mount
    resp = owner.get("/api/raw/download", params={"path": "work-laptop/dumps/summary.txt"})
    assert resp.status_code == 200 and WORK_MARKER in resp.text
    assert resp.headers["content-disposition"].startswith('attachment; filename="summary.txt"')


def test_mounted_work_root_is_searchable(owner):
    everywhere = owner.get("/api/raw/search", params={"q": WORK_MARKER.upper()}).json()
    assert sorted(h["path"] for h in everywhere["results"]) == [
        "work-laptop/2026-11-22.md",
        "work-laptop/dumps/summary.txt",
    ]
    within = owner.get("/api/raw/search", params={"q": WORK_MARKER, "path": "work-laptop/dumps"})
    assert [h["path"] for h in within.json()["results"]] == ["work-laptop/dumps/summary.txt"]
    # The search of the whole area still covers the main root, and a search inside the mount
    # stays inside it.
    assert owner.get("/api/raw/search", params={"q": MARKER}).json()["results"]
    inside = owner.get("/api/raw/search", params={"q": MARKER, "path": "work-laptop"}).json()
    assert inside["results"] == []


def test_mounted_work_root_takes_precedence_over_a_real_folder(owner):
    """raw/work-laptop exists in the fixture too; with the mount set it is never served."""
    for url, params in [
        ("/api/raw/file", {"path": "work-laptop/2026-11-20.md"}),
        ("/api/raw/download", {"path": "work-laptop/2026-11-20.md"}),
        ("/api/raw/file", {"path": "notes/shadow.md"}),  # a symlink into raw/work-laptop
        ("/api/raw/download", {"path": "notes/shadow.md"}),
    ]:
        assert owner.get(url, params=params).status_code == 404, (url, params)
    notes = owner.get("/api/raw/list", params={"path": "notes"}).json()
    assert "shadow.md" not in [e["name"] for e in notes["entries"]]
    hits = owner.get("/api/raw/search", params={"q": SHADOWED_MARKER}).json()
    assert hits["results"] == []


def test_without_the_mount_a_real_work_laptop_folder_is_an_ordinary_folder(owner, monkeypatch):
    monkeypatch.setattr(settings, "RAW_WORK_DIR", None)
    listing = owner.get("/api/raw/list", params={"path": "work-laptop"}).json()
    assert [e["name"] for e in listing["entries"]] == ["2026-11-20.md"]
    data = owner.get("/api/raw/file", params={"path": "work-laptop/2026-11-20.md"}).json()
    assert SHADOWED_MARKER in data["content"]
    hits = owner.get("/api/raw/search", params={"q": SHADOWED_MARKER}).json()["results"]
    assert [h["path"] for h in hits] == ["work-laptop/2026-11-20.md"]
    assert owner.get("/api/raw/search", params={"q": WORK_MARKER}).json()["results"] == []


@pytest.mark.parametrize("work_dir", [None, "", "/definitely/not/here"])
def test_work_laptop_is_absent_when_the_mount_is_unset_or_missing(
    owner, monkeypatch, tmp_path, work_dir
):
    main = tmp_path / "raw"
    (main / "house-transcripts").mkdir(parents=True)
    monkeypatch.setattr(settings, "RAW_DIR", str(main))
    monkeypatch.setattr(settings, "RAW_WORK_DIR", work_dir)
    names = [e["name"] for e in owner.get("/api/raw/list").json()["entries"]]
    assert names == ["house-transcripts"]
    for url in ("/api/raw/list", "/api/raw/file", "/api/raw/download"):
        assert owner.get(url, params={"path": "work-laptop"}).status_code == 404
    assert owner.get("/api/raw/search", params={"q": WORK_MARKER}).json()["results"] == []


def test_the_mount_alone_does_not_open_the_area(owner, monkeypatch):
    monkeypatch.setattr(settings, "RAW_DIR", None)
    assert_all_hidden(owner)


def test_mounted_work_root_is_404_for_everyone_else(server, owner, viewer, ambient_key, anon):
    """The work-laptop requests are part of RAW_REQUESTS; spell them out once more here."""
    grant(owner, viewer.user_id, "folder", "knowledge")
    keyed = TestClient(app, headers={"X-API-Key": ambient_key})
    for client in (viewer, keyed, anon, login(server, EDITOR)):
        for url, params in RAW_REQUESTS:
            if "work-laptop" in params.get("path", "") or params.get("q") == WORK_MARKER:
                resp = client.get(url, params=params)
                assert resp.status_code == 404, (url, params)
                assert WORK_MARKER not in resp.text


# --- path safety ------------------------------------------------------------------


@pytest.mark.parametrize(
    "path",
    [
        "../vault/knowledge/Alice Example.md",
        "notes/../../vault/knowledge/Alice Example.md",
        "/etc/passwd",
        "//etc/passwd",
        "C:/Windows/win.ini",
        "notes\\readme.txt",
        "notes/escape.md",  # symlink to a vault file
        "notes/outside",  # symlink to the vault folder
        "notes/outside/knowledge/Alice Example.md",
        "notes/.secret.txt",
        "notes/readme.txt\x00.md",
        "does/not/exist.md",
    ],
)
def test_paths_outside_the_root_are_refused(owner, path):
    for url in ("/api/raw/list", "/api/raw/file", "/api/raw/download"):
        resp = owner.get(url, params={"path": path})
        assert resp.status_code == 404, (url, path, resp.status_code)


@pytest.mark.parametrize(
    "path",
    [
        "work-laptop/../notes/readme.txt",  # .. never crosses from the mount to the main root
        "work-laptop/../../vault/knowledge/Alice Example.md",
        "work-laptop/to-main.txt",  # symlink to a main-root file
        "work-laptop/to-main-dir",  # symlink to a main-root folder
        "work-laptop/to-main-dir/readme.txt",
        "work-laptop/to-vault.md",  # symlink to a vault file
        "work-laptop/.hidden.txt",
        "work-laptop/dumps\\summary.txt",
        "work-laptop/2026-11-22.md\x00.txt",
        "work-laptop/2026-11-20.md",  # only in the replaced raw/work-laptop
        "notes/shadow.md",  # main-root symlink into the replaced raw/work-laptop
        "/raw-work/2026-11-22.md",
        "work-laptop/missing.md",
    ],
)
def test_paths_escaping_across_the_two_roots_are_refused(owner, path):
    for url in ("/api/raw/list", "/api/raw/file", "/api/raw/download"):
        resp = owner.get(url, params={"path": path})
        assert resp.status_code == 404, (url, path, resp.status_code)
    resp = owner.get("/api/raw/search", params={"q": "the", "path": path})
    assert resp.status_code == 404, ("search", path, resp.status_code)


def test_searching_the_mount_never_follows_symlinks_out(owner):
    data = owner.get("/api/raw/search", params={"q": MARKER, "path": "work-laptop"}).json()
    assert data["results"] == []
    alice = owner.get("/api/raw/search", params={"q": "Alice", "path": "work-laptop"}).json()
    assert alice["results"] == []
    hidden = owner.get("/api/raw/search", params={"q": "hidden marmalade"}).json()
    assert hidden["results"] == []


def test_listing_hides_escaping_symlinks_and_hidden_files(owner):
    notes = owner.get("/api/raw/list", params={"path": "notes"}).json()
    names = [e["name"] for e in notes["entries"]]
    assert names == ["inside.md", "photo.bin", "readme.txt"]
    assert notes["breadcrumbs"] == [
        {"name": "Raw", "path": ""},
        {"name": "notes", "path": "notes"},
    ]
    by_name = {e["name"]: e for e in notes["entries"]}
    assert by_name["photo.bin"]["text"] is False and by_name["photo.bin"]["size"] == 16
    assert by_name["readme.txt"]["text"] is True


# --- files ------------------------------------------------------------------------


def test_text_files_are_served_as_text(owner):
    data = owner.get("/api/raw/file", params={"path": "notes/readme.txt"}).json()
    assert data["text"] is True and MARKER in data["content"]
    assert data["name"] == "readme.txt"
    md = owner.get("/api/raw/file", params={"path": "house-transcripts/2026/2026-11-21.md"}).json()
    assert md["content"].startswith("08:00:00")
    inside = owner.get("/api/raw/file", params={"path": "notes/inside.md"}).json()
    assert inside["path"] == "notes/readme.txt"  # a symlink inside the root resolves


SPACED = "one-off/2026-11-20 tea & toast #2+jam.md"
SPACED_MARKER = "walrus"


@pytest.mark.parametrize(
    "path", ["notes/readme.txt", SPACED, "work-laptop/2026-11-22.md", "work-laptop/inside.md"]
)
def test_list_on_a_file_answers_with_the_file(owner, path):
    """The shareable /raw?path=<file> link asks /raw/list; a file comes back as the file."""
    listed = owner.get("/api/raw/list", params={"path": path})
    assert listed.status_code == 200, listed.text
    data = listed.json()
    assert data["kind"] == "file"
    assert {k: v for k, v in data.items() if k != "kind"} == owner.get(
        "/api/raw/file", params={"path": path}
    ).json()
    assert data["content"] and data["breadcrumbs"][-1]["path"] == data["path"]
    assert owner.get("/api/raw/list", params={"path": "notes"}).json()["kind"] == "dir"


def test_a_spaced_file_name_round_trips(owner):
    # httpx encodes the space, &, # and + in the query string; the server decodes them back.
    data = owner.get("/api/raw/list", params={"path": SPACED}).json()
    assert data["path"] == SPACED and data["name"] == "2026-11-20 tea & toast #2+jam.md"
    assert SPACED_MARKER in data["content"]
    assert data["breadcrumbs"] == [
        {"name": "Raw", "path": ""},
        {"name": "one-off", "path": "one-off"},
        {"name": "2026-11-20 tea & toast #2+jam.md", "path": SPACED},
    ]
    folder = owner.get("/api/raw/list", params={"path": "one-off"}).json()
    assert [e["path"] for e in folder["entries"]] == [SPACED]
    raw_query = "/api/raw/list?path=one-off/2026-11-20%20tea%20%26%20toast%20%232%2Bjam.md"
    assert owner.get(raw_query).json()["path"] == SPACED


def test_a_file_link_is_404_for_everyone_else(server, owner, viewer, ambient_key, anon):
    grant(owner, viewer.user_id, "folder", "knowledge")
    keyed = TestClient(app, headers={"X-API-Key": ambient_key})
    for client in (viewer, keyed, anon, login(server, EDITOR)):
        for path in (SPACED, "notes/readme.txt", "work-laptop/2026-11-22.md"):
            resp = client.get("/api/raw/list", params={"path": path})
            assert resp.status_code == 404 and resp.json() == {"detail": "Not found"}
            assert SPACED_MARKER not in resp.text and WORK_MARKER not in resp.text


def test_binary_files_are_listed_and_downloaded_as_attachments(owner):
    data = owner.get("/api/raw/file", params={"path": "notes/photo.bin"}).json()
    assert data["text"] is False and data["content"] is None and data["size"] == 16
    resp = owner.get("/api/raw/download", params={"path": "notes/photo.bin"})
    assert resp.status_code == 200
    assert resp.headers["content-type"] == "application/octet-stream"
    assert resp.headers["content-disposition"].startswith('attachment; filename="photo.bin"')
    assert resp.headers["x-content-type-options"] == "nosniff"
    assert resp.content.startswith(b"\x89PNG")
    text = owner.get("/api/raw/download", params={"path": "notes/readme.txt"})
    assert text.headers["content-type"] == "text/plain; charset=utf-8"
    assert text.headers["content-disposition"].startswith("attachment;")


# --- transcripts ------------------------------------------------------------------


def test_transcript_calendar_lists_days_with_files(owner):
    cal = owner.get("/api/raw/transcripts/calendar").json()
    assert cal["available"] is True
    assert [d["date"] for d in cal["days"]] == ["2025-12-31", "2026-11-20", "2026-11-21"]
    assert cal["years"] == ["2026", "2025"]
    assert all(d["size"] > 0 for d in cal["days"])


def test_transcript_day_is_time_ordered_with_rooms(owner):
    day = owner.get("/api/raw/transcripts/2026-11-20").json()
    times = [line["time"] for line in day["lines"]]
    assert times == sorted(times) and times[0] == "06:58:03"
    assert day["lines"][0]["room"] == "Bedroom"
    lunch = next(line for line in day["lines"] if line["room"] == "Office")
    assert lunch["text"] == "Lunch in ten minutes.\nand bring the blue mug please"
    assert {r["name"]: r["count"] for r in day["rooms"]} == {
        "Bedroom": 1,
        "Kitchen": 2,
        "Living Room": 1,
        "Office": 1,
    }
    assert day["path"] == "house-transcripts/2026/2026-11-20.md"
    assert day["previous"] == "2025-12-31" and day["next"] == "2026-11-21"
    for bad in ("2026-11-19", "2026-13-01", "../etc", "2026-11-20.md"):
        assert owner.get(f"/api/raw/transcripts/{bad}").status_code == 404, bad


def test_transcript_parser_tolerates_variants():
    text = "---\ndate: 2026-11-20\n---\n# Heading\nstray line\n- 9:05 – Hall: hi\n08:00:00 - Den: a: b\n"
    lines, unparsed = parse_transcript(text)
    assert unparsed == 1
    assert lines == [
        {"time": "08:00:00", "room": "Den", "text": "a: b", "line": 7},
        {"time": "09:05", "room": "Hall", "text": "hi", "line": 6},
    ]


# --- search -----------------------------------------------------------------------


def test_raw_search_greps_on_demand_and_skips_hidden_files(owner):
    data = owner.get("/api/raw/search", params={"q": MARKER.upper()}).json()
    paths = sorted({r["path"] for r in data["results"]})
    assert paths == ["house-transcripts/2026/2026-11-20.md", "notes/readme.txt"]
    assert data["truncated"] is False and data["timed_out"] is False
    within = owner.get("/api/raw/search", params={"q": MARKER, "path": "notes"}).json()
    assert [r["path"] for r in within["results"]] == ["notes/readme.txt"]
    assert owner.get("/api/raw/search", params={"q": "x"}).status_code == 422


def test_raw_search_is_bounded(owner, monkeypatch):
    monkeypatch.setattr(settings, "RAW_SEARCH_MAX_RESULTS", 1)
    data = owner.get("/api/raw/search", params={"q": "the"}).json()
    assert len(data["results"]) == 1 and data["truncated"] is True
    monkeypatch.setattr(settings, "RAW_SEARCH_MAX_RESULTS", 200)
    monkeypatch.setattr(settings, "RAW_SEARCH_SECONDS", 0)
    data = owner.get("/api/raw/search", params={"q": "the"}).json()
    assert data["timed_out"] is True and data["results"] == []


# --- never indexed ----------------------------------------------------------------


def test_raw_files_never_reach_the_index_or_default_search(owner):
    graph = owner.get("/api/graph", params={"scope": "all", "include_diary": "true"}).json()
    recent = owner.get("/api/recent").json()
    for marker in (MARKER, WORK_MARKER, SHADOWED_MARKER, SPACED_MARKER):
        assert owner.get("/api/search", params={"q": marker}).json()["results"] == []
        assert marker not in str(graph) and marker not in str(recent)
    for folder in ("house-transcripts", "work-laptop"):
        assert not any(folder in n["id"] for n in graph["nodes"])
        assert folder not in str(recent)
