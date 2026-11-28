"""Sign-in gating, allowlist, roles, and where Google sign-in lands afterwards."""

from __future__ import annotations

import pytest
from fastapi.responses import RedirectResponse
from fastapi.testclient import TestClient

from app.main import app
from app.routers import auth as auth_module
from app.routers.auth import safe_next
from tests.api.conftest import OWNER, VIEWER, login


def test_unauthenticated_requests_are_rejected(anon):
    assert anon.get("/api/me").status_code == 401
    assert anon.get("/api/notes/knowledge/Alice Example.md").status_code == 401
    assert anon.get("/api/search?q=alice").status_code == 401
    assert anon.get("/api/graph").status_code == 401
    assert anon.get("/api/health").status_code == 200  # the only public endpoint


def test_dev_login_respects_the_allowlist(server, anon):
    resp = anon.post("/api/auth/dev-login", json={"email": "stranger@example.com"})
    assert resp.status_code == 403
    resp = anon.post("/api/auth/dev-login", json={"email": "not-an-email"})
    assert resp.status_code == 422


def test_owner_role_comes_from_the_owner_email(owner):
    me = owner.get("/api/me").json()
    assert me["email"] == OWNER
    assert me["role"] == "owner"
    assert me["kind"] == "session"
    assert me["scope"]["all"] is True


def test_new_allowed_users_are_viewers_with_no_scope(server):
    client = login(server, VIEWER)
    me = client.get("/api/me").json()
    assert me["role"] == "viewer"
    assert me["scope"]["all"] is False


def test_owner_can_allowlist_and_the_new_user_can_sign_in(server, owner, anon):
    email = "friend@example.com"
    resp = owner.post("/api/users/allowlist", json={"email": email})
    assert resp.status_code == 201
    entry_id = resp.json()["id"]
    assert anon.post("/api/auth/dev-login", json={"email": email}).status_code == 200
    assert owner.delete(f"/api/users/allowlist/{entry_id}").status_code == 204
    # Already a user, so still allowed after the allowlist entry is gone.
    assert anon.post("/api/auth/dev-login", json={"email": email}).status_code == 200


def test_owner_only_endpoints(viewer, owner):
    assert viewer.get("/api/users").status_code == 403
    assert viewer.get("/api/api-keys").status_code == 403
    assert viewer.get("/api/settings/ambient-scope").status_code == 403
    assert viewer.post("/api/admin/rebuild").status_code == 403
    assert viewer.put("/api/graph/layout", json={"positions": {}}).status_code == 403
    assert owner.get("/api/users").status_code == 200


def test_owner_cannot_demote_themselves(owner):
    me = owner.get("/api/me").json()
    resp = owner.patch(f"/api/users/{me['id']}", json={"role": "viewer"})
    assert resp.status_code == 400


def test_role_change_and_access_requests(owner, viewer):
    resp = owner.patch(f"/api/users/{viewer.user_id}", json={"role": "editor"})
    assert resp.status_code == 200 and resp.json()["role"] == "editor"
    assert viewer.get("/api/me").json()["role"] == "editor"
    owner.patch(f"/api/users/{viewer.user_id}", json={"role": "viewer"})

    resp = viewer.post("/api/access-requests", json={"message": "please"})
    assert resp.status_code == 201
    req = resp.json()
    assert req["email"] == VIEWER and req["status"] == "open"
    listed = owner.get("/api/access-requests").json()
    assert any(r["id"] == req["id"] for r in listed)
    assert viewer.get("/api/access-requests").status_code == 403
    resp = owner.post(f"/api/access-requests/{req['id']}/resolve")
    assert resp.json()["status"] == "resolved"


def test_logout_clears_the_session(server):
    client = login(server, VIEWER)
    assert client.get("/api/me").status_code == 200
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/me").status_code == 401


def test_auth_config_reports_dev_login(anon):
    cfg = anon.get("/api/auth/config").json()
    assert cfg == {
        "google_configured": False,
        "dev_login": True,
        "demo_mode": False,
        "demo_url": None,
    }
    assert anon.get("/api/auth/google/login").status_code == 503


# --- the login return path ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("requested", "expected"),
    [
        ("/drift", "/drift"),
        ("/notes/knowledge/Alice%20Example.md?x=1", "/notes/knowledge/Alice%20Example.md?x=1"),
        (None, "/"),
        ("", "/"),
        ("drift", "/"),
        ("https://evil.example/phish", "/"),
        ("//evil.example", "/"),
        ("/\\evil.example", "/"),
        ("/login", "/"),
        ("/login?next=/drift", "/"),
    ],
)
def test_safe_next_keeps_same_origin_paths_only(requested, expected):
    assert safe_next(requested) == expected


class _FakeGoogle:
    """Stands in for Authlib's Google client: no network, one fixed account."""

    def __init__(self, userinfo: dict | None, *, exchange_fails: bool = False):
        self.userinfo = userinfo
        self.exchange_fails = exchange_fails
        self.redirect_uris: list[str] = []

    async def authorize_redirect(self, request, redirect_uri: str):
        self.redirect_uris.append(redirect_uri)
        request.session["_state_google_fake"] = {"data": {"redirect_uri": redirect_uri}}
        return RedirectResponse(
            url="https://accounts.google.com/o/oauth2/v2/auth?state=fake", status_code=302
        )

    async def authorize_access_token(self, request):
        if self.exchange_fails:
            raise RuntimeError("mismatching_state")
        return {"userinfo": self.userinfo}


class _FakeOAuth:
    def __init__(self, google: _FakeGoogle):
        self.google = google


@pytest.fixture
def fake_google(monkeypatch):
    """Route the Google endpoints to a fake client signing in the owner."""
    google = _FakeGoogle({"sub": "google-sub-1", "email": OWNER, "email_verified": True})
    monkeypatch.setattr(auth_module, "oauth_client", lambda: _FakeOAuth(google))
    return google


def _start_google_login(client: TestClient, next_path: str | None):
    params = {"next": next_path} if next_path is not None else {}
    resp = client.get("/api/auth/google/login", params=params, follow_redirects=False)
    assert resp.status_code == 302
    assert resp.headers["location"].startswith("https://accounts.google.com/")
    return resp


def _finish_google_login(client: TestClient):
    return client.get(
        "/api/auth/google/callback",
        params={"code": "fake-code", "state": "fake"},
        follow_redirects=False,
    )


def test_google_sign_in_returns_to_the_requested_page(server, fake_google):
    """Open /drift signed out, sign in with Google, land on /drift (not Home)."""
    client = TestClient(app)
    _start_google_login(client, "/drift")
    resp = _finish_google_login(client)
    assert resp.status_code == 302
    assert resp.headers["location"] == "/drift"
    assert client.get("/api/me").json()["email"] == OWNER


def test_google_sign_in_without_a_return_path_lands_on_home(server, fake_google):
    client = TestClient(app)
    _start_google_login(client, None)
    resp = _finish_google_login(client)
    assert resp.status_code == 302
    assert resp.headers["location"] == "/"


def test_google_sign_in_never_redirects_off_site(server, fake_google):
    client = TestClient(app)
    _start_google_login(client, "https://evil.example/phish")
    assert _finish_google_login(client).headers["location"] == "/"
    _start_google_login(client, "//evil.example")
    assert _finish_google_login(client).headers["location"] == "/"


def test_google_sign_in_return_path_is_used_once(server, fake_google):
    client = TestClient(app)
    _start_google_login(client, "/drift")
    assert _finish_google_login(client).headers["location"] == "/drift"
    # A stray second callback (iOS Home Screen apps can deliver it twice) goes to Home.
    assert _finish_google_login(client).headers["location"] == "/"


def test_duplicate_callback_with_a_live_session_keeps_the_return_path(server, fake_google):
    client = TestClient(app)
    _start_google_login(client, "/drift")
    assert _finish_google_login(client).headers["location"] == "/drift"
    fake_google.exchange_fails = True  # the second delivery's code is already spent
    _start_google_login(client, "/drift")
    resp = _finish_google_login(client)
    assert resp.status_code == 302
    assert resp.headers["location"] == "/drift"
    assert client.get("/api/me").json()["email"] == OWNER
