"""Sign-in gating, allowlist, roles."""

from __future__ import annotations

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
    assert cfg == {"google_configured": False, "dev_login": True}
    assert anon.get("/api/auth/google/login").status_code == 503
