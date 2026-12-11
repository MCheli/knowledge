"""The Notes MCP connector at /mcp: the MCP server and its OAuth wiring.

Tools: notes_* (app.connector.notes, forwarded to basic-memory, the same backend and behaviour
as homelab-mcp's), raw_* and template_* (app.connector.files, read-only). Sign-in is the
vendored mcp_oauth module (app/vendor/mcp_oauth, from MCheli/mcp-oauth; never edit the copy):
claude.ai registers, the person signs in with Google through this app's existing callback
(/api/auth/google/callback calls handle_google_callback_if_mcp first), and only the app's own
allowed emails (KNOWLEDGE_ALLOWED_EMAILS + KNOWLEDGE_OWNER_EMAIL) get a token. Its tables live
in app.sqlite under the prefix "mcp_oauth_", beside the app's own (no Alembic here).

Two service keys may stand in for a sign-in, both acting as the owner: the agent key (scripts,
end-to-end checks; sha256 hex in KNOWLEDGE_MCP_AGENT_KEY_SHA256) and the k3s Claude Code pods'
key (KNOWLEDGE_MCP_POD_KEY_SHA256). Every tool call is logged with its caller ("agent",
"agent-pod" or the signed-in email; app.connector.caller). The app's own API keys (kn_...) are
not accepted: they are scoped to the web reader, never to writes or the raw dumps.
"""

from __future__ import annotations

import hashlib
import logging

from fastapi import FastAPI
from mcp.server.mcpserver import MCPServer

from app.config import settings
from app.connector.caller import service_key_label
from app.connector.files import FILES_INSTRUCTIONS, register_file_tools
from app.connector.notes import NOTES_INSTRUCTIONS, NotesBridge, register_notes_tools

logger = logging.getLogger("knowledge.connector")

TABLE_PREFIX = "mcp_oauth_"
GOOGLE_CALLBACK_PATH = "/api/auth/google/callback"
DEV_PUBLIC_URL = "http://localhost:8000"


def build_bridge() -> NotesBridge | None:
    if not settings.BASIC_MEMORY_URL:
        return None
    return NotesBridge(
        settings.BASIC_MEMORY_URL,
        project=settings.BASIC_MEMORY_PROJECT,
        timeout=settings.BASIC_MEMORY_TIMEOUT_SECONDS,
    )


def build_server(bridge: NotesBridge | None) -> MCPServer:
    server = MCPServer(
        "knowledge-notes",
        instructions=(NOTES_INSTRUCTIONS if bridge else "") + FILES_INSTRUCTIONS,
    )
    register_notes_tools(server, bridge)
    register_file_tools(server)
    return server


def is_allowed(email: str) -> bool:
    return email.lower() in settings.allowed_emails


def verify_agent_key(token: str) -> str | None:
    """The owner's email for the agent key or the pod key, else None (each key is stored as
    sha256 only; see app.connector.caller)."""
    owner = settings.owner_email
    if not owner or not token:
        return None
    return owner if service_key_label(token) else None


def state_secret() -> str:
    """mcp_oauth's signing secret, derived from the JWT secret (64 hex chars, never the same
    value, and long enough even for the short dev default)."""
    return hashlib.sha256(("knowledge-mcp-oauth:" + settings.JWT_SECRET).encode()).hexdigest()


def public_url() -> str | None:
    if settings.PUBLIC_URL:
        return settings.PUBLIC_URL.rstrip("/")
    return None if settings.is_production else DEV_PUBLIC_URL


def mount_connector(app: FastAPI):
    """Mount /mcp and the authorization server on `app` (in front of its routes), or log why not.

    Returns the MCPMount, or None when the connector is off.
    """
    if not settings.MCP_ENABLED:
        logger.info("Notes MCP connector off (KNOWLEDGE_MCP_ENABLED=false).")
        return None
    if settings.DEMO_MODE:  # the public demo has no notes, raw dumps or sign-in to connect to
        logger.info("Notes MCP connector off in demo mode.")
        return None
    base = public_url()
    if base is None:
        logger.warning("Notes MCP connector off: KNOWLEDGE_PUBLIC_URL is unset in production.")
        return None
    from app.db.base import engine
    from app.vendor.mcp_oauth import OAuthConfig, OAuthStore, mount_mcp

    if not (settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET):
        logger.warning(
            "Notes MCP connector: Google OAuth is not configured; only the service keys work."
        )
    bridge = build_bridge()
    if bridge is None:
        logger.warning("Notes MCP connector: KNOWLEDGE_BASIC_MEMORY_URL unset; no notes_* tools.")
    config = OAuthConfig(
        app_name="Knowledge notes",
        public_base_url=base,
        google_client_id=settings.GOOGLE_CLIENT_ID or "",
        google_client_secret=settings.GOOGLE_CLIENT_SECRET or "",
        google_redirect_uri=settings.GOOGLE_REDIRECT_URI or base + GOOGLE_CALLBACK_PATH,
        state_secret=state_secret(),
        is_allowed=is_allowed,
        api_key_verifier=verify_agent_key,
        scope="knowledge",
        token_prefix="knmcp",
    )
    store = OAuthStore(engine(), table_prefix=TABLE_PREFIX)
    return mount_mcp(app, build_server(bridge), config, store)
