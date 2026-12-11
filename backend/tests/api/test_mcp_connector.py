"""The Notes MCP connector mounted on the app: OAuth metadata, auth on /mcp, the agent key,
and that neither the SPA catch-all nor the app's own login get in its way."""

from __future__ import annotations

import json
import logging

from fastapi.testclient import TestClient

from app.connector import caller
from app.connector import server as connector
from app.main import app
from tests.conftest import MCP_AGENT_KEY, MCP_POD_KEY

MCP_HEADERS = {
    "Accept": "application/json, text/event-stream",
    "Content-Type": "application/json",
    "MCP-Protocol-Version": "2025-06-18",
}


def rpc(client: TestClient, method: str, params: dict | None = None, token: str | None = None):
    headers = dict(MCP_HEADERS)
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params or {}}
    return client.post("/mcp", headers=headers, content=json.dumps(body))


def initialize(client: TestClient, token: str):
    return rpc(
        client,
        "initialize",
        {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "test", "version": "0"},
        },
        token,
    )


def test_oauth_metadata_is_served_by_the_connector(server):
    pr = server.get("/.well-known/oauth-protected-resource")
    assert pr.status_code == 200, pr.text
    assert pr.json()["resource"] == "http://localhost:8000/mcp"
    pr_mcp = server.get("/.well-known/oauth-protected-resource/mcp")
    assert pr_mcp.status_code == 200 and pr_mcp.json() == pr.json()
    asm = server.get("/.well-known/oauth-authorization-server").json()
    assert asm["issuer"].rstrip("/") == "http://localhost:8000"
    assert asm["registration_endpoint"].endswith("/register")
    assert "S256" in asm["code_challenge_methods_supported"]


def test_mcp_needs_a_token(server):
    resp = rpc(server, "tools/list")
    assert resp.status_code == 401
    assert "resource_metadata" in resp.headers.get("www-authenticate", "")
    assert rpc(server, "tools/list", token="knmcp_wrong").status_code == 401


def test_app_api_keys_are_not_connector_tokens(server, owner):
    created = owner.post("/api/api-keys", json={"name": "reader"})
    assert created.status_code in (200, 201), created.text
    raw_key = created.json().get("key") or created.json().get("raw_key")
    assert raw_key
    assert rpc(server, "tools/list", token=raw_key).status_code == 401


def test_agent_key_lists_and_calls_tools(server):
    init = initialize(server, MCP_AGENT_KEY)
    assert init.status_code == 200, init.text
    assert init.json()["result"]["serverInfo"]["name"] == "knowledge-notes"
    listed = rpc(server, "tools/list", token=MCP_AGENT_KEY)
    assert listed.status_code == 200, listed.text
    names = {t["name"] for t in listed.json()["result"]["tools"]}
    assert {"notes_search", "notes_write", "raw_read", "template_read"} <= names
    called = rpc(
        server,
        "tools/call",
        {"name": "template_read", "arguments": {"name": "knowledge.md"}},
        MCP_AGENT_KEY,
    )
    assert called.status_code == 200, called.text
    result = called.json()["result"]
    assert result.get("isError") is not True
    assert "templates/knowledge.md" in result["content"][0]["text"]


def test_agent_key_acts_as_the_owner_only_while_configured(monkeypatch):
    assert connector.verify_agent_key(MCP_AGENT_KEY) == "owner@example.com"
    assert connector.verify_agent_key("nope") is None
    monkeypatch.setattr(connector.settings, "MCP_AGENT_KEY_SHA256", None)
    assert connector.verify_agent_key(MCP_AGENT_KEY) is None


def test_pod_key_lists_and_calls_tools(server):
    init = initialize(server, MCP_POD_KEY)
    assert init.status_code == 200, init.text
    listed = rpc(server, "tools/list", token=MCP_POD_KEY)
    assert listed.status_code == 200, listed.text
    names = {t["name"] for t in listed.json()["result"]["tools"]}
    assert {"notes_search", "notes_write", "raw_read", "template_read"} <= names


def test_pod_key_acts_as_the_owner_only_while_configured(monkeypatch):
    assert connector.verify_agent_key(MCP_POD_KEY) == "owner@example.com"
    assert connector.verify_agent_key(MCP_POD_KEY + "x") is None
    assert connector.verify_agent_key("") is None
    # Unset turns the pod key off and leaves the agent key working.
    monkeypatch.setattr(connector.settings, "MCP_POD_KEY_SHA256", None)
    assert connector.verify_agent_key(MCP_POD_KEY) is None
    assert connector.verify_agent_key(MCP_AGENT_KEY) == "owner@example.com"


def test_wrong_and_unset_pod_key_are_refused(server, monkeypatch):
    assert rpc(server, "tools/list", token="knmcp_pod_wrong").status_code == 401
    monkeypatch.setattr(connector.settings, "MCP_POD_KEY_SHA256", None)
    assert rpc(server, "tools/list", token=MCP_POD_KEY).status_code == 401


def test_service_key_labels():
    assert caller.service_key_label(MCP_POD_KEY) == "agent-pod"
    assert caller.service_key_label(MCP_AGENT_KEY) == "agent"
    assert caller.service_key_label("knmcp_other") is None


def _call_template_read(server, token):
    called = rpc(
        server,
        "tools/call",
        {"name": "template_read", "arguments": {"name": "knowledge.md"}},
        token,
    )
    assert called.status_code == 200, called.text
    assert called.json()["result"].get("isError") is not True


def _call_lines(caplog) -> list[str]:
    return [r.getMessage() for r in caplog.records if r.name == "knowledge.connector.calls"]


def test_pod_key_calls_are_logged_as_agent_pod(server, caplog):
    caplog.set_level(logging.INFO, logger="knowledge.connector.calls")
    _call_template_read(server, MCP_POD_KEY)
    lines = _call_lines(caplog)
    assert lines == ["mcp tool template_read called by agent-pod"]
    assert MCP_POD_KEY not in caplog.text


def test_agent_key_calls_are_logged_as_agent(server, caplog):
    caplog.set_level(logging.INFO, logger="knowledge.connector.calls")
    _call_template_read(server, MCP_AGENT_KEY)
    assert _call_lines(caplog) == ["mcp tool template_read called by agent"]
    assert MCP_AGENT_KEY not in caplog.text


def test_allowlist_is_the_apps_own_setting():
    assert connector.is_allowed("owner@example.com")
    assert connector.is_allowed("Viewer@Example.com")
    assert not connector.is_allowed("stranger@example.com")


def test_spa_catch_all_never_swallows_connector_paths(server):
    resp = server.post(
        "/register",
        json={"redirect_uris": ["https://evil.example/cb"], "client_name": "x"},
    )
    assert resp.status_code == 400  # the registration handler refused the redirect URI
    assert "redirect" in resp.text.lower()
    paths = [getattr(r, "path", "") for r in app.router.routes]
    first_app_route = next(i for i, p in enumerate(paths) if p.startswith("/api/"))
    assert paths.index("/mcp") < first_app_route


def test_app_google_callback_still_handles_its_own_state(anon):
    # A state that isn't an mcp_oauth JWT goes on to the app's own login (Google isn't
    # configured in tests, hence 503), never to an MCP error page.
    resp = anon.get("/api/auth/google/callback?state=plain-authlib-state&code=x")
    assert resp.status_code == 503


def test_connector_never_mounts_in_demo_mode(monkeypatch):
    from fastapi import FastAPI

    monkeypatch.setattr(connector.settings, "DEMO_MODE", True)
    bare = FastAPI()
    assert connector.mount_connector(bare) is None
    assert "/mcp" not in [getattr(r, "path", "") for r in bare.router.routes]


def test_state_secret_is_derived_and_long_enough():
    secret = connector.state_secret()
    assert len(secret) == 64 and secret != connector.settings.JWT_SECRET
