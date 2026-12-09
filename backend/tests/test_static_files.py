"""SPA fallback must only serve files inside the static directory."""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.main import IMMUTABLE, mount_spa, static_file


def test_serves_file_inside_static_dir(tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    (static / "favicon.svg").write_text("<svg/>")
    assert static_file(static, "favicon.svg") == (static / "favicon.svg").resolve()


def test_missing_file_returns_none(tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    assert static_file(static, "notes") is None


def test_parent_traversal_is_refused(tmp_path):
    static = tmp_path / "static"
    static.mkdir()
    (tmp_path / "secret.txt").write_text("nope")
    assert static_file(static, "../secret.txt") is None
    assert static_file(static, "assets/../../secret.txt") is None


ENTRY = '<!doctype html><script type="module" src="/assets/index-abc.js"></script>'


@pytest.fixture
def spa(tmp_path):
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / "index.html").write_text(ENTRY)
    (static / "manifest.webmanifest").write_text("{}")
    (static / "favicon.svg").write_text("<svg/>")
    (static / "assets" / "index-abc.js").write_text("export {}")
    target = FastAPI()
    mount_spa(target, static)
    return TestClient(target)


@pytest.mark.parametrize(
    "path", ["/", "/index.html", "/notes/People/Alice.md", "/diary/2026-11-20"]
)
def test_html_is_always_revalidated(spa, path):
    response = spa.get(path)
    assert response.status_code == 200
    assert response.text == ENTRY
    assert response.headers["cache-control"] == "no-cache"


def test_manifest_is_always_revalidated(spa):
    assert spa.get("/manifest.webmanifest").headers["cache-control"] == "no-cache"


def test_hashed_assets_are_immutable(spa):
    response = spa.get("/assets/index-abc.js")
    assert response.status_code == 200
    assert response.headers["cache-control"] == IMMUTABLE
    etag = response.headers["etag"]
    revalidated = spa.get("/assets/index-abc.js", headers={"If-None-Match": etag})
    assert revalidated.status_code == 304
    assert revalidated.headers["cache-control"] == IMMUTABLE


def test_missing_asset_is_not_cached(spa):
    response = spa.get("/assets/index-old.js")
    assert response.status_code == 404
    assert "cache-control" not in response.headers


def test_other_public_files_keep_the_edge_default(spa):
    assert "cache-control" not in spa.get("/favicon.svg").headers
