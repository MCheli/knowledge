"""Who a /mcp call comes from: the service keys, and the label the connector logs per tool call.

Two service keys may stand in for a sign-in, each stored as its sha256 hex only and each acting
as the owner (the same scope as the owner's OAuth grant):

- KNOWLEDGE_MCP_AGENT_KEY_SHA256: the agent key (scripts, end-to-end checks), label "agent".
- KNOWLEDGE_MCP_POD_KEY_SHA256: the key of the Claude Code pods on the home k3s cluster,
  label "agent-pod".

A signed-in caller's label is the email of its grant. The connector keeps no audit table of
its own and basic-memory records no author, so every tool call is logged at INFO with its
caller's label (never the token or the arguments).
"""

from __future__ import annotations

import hashlib
import hmac
import logging

from app.config import settings

log = logging.getLogger("knowledge.connector.calls")

AGENT_LABEL = "agent"
POD_LABEL = "agent-pod"


def key_matches(token: str, expected_sha256: str | None) -> bool:
    """True when sha256(token) is `expected_sha256` (hex, any case), compared in constant time."""
    if not token or not expected_sha256:
        return False
    digest = hashlib.sha256(token.encode()).hexdigest()
    return hmac.compare_digest(digest, expected_sha256.strip().lower())


def service_key_label(token: str) -> str | None:
    """The label of a configured service key ("agent-pod" or "agent"), else None."""
    if key_matches(token, settings.MCP_POD_KEY_SHA256):
        return POD_LABEL
    if key_matches(token, settings.MCP_AGENT_KEY_SHA256):
        return AGENT_LABEL
    return None


def caller_label() -> str:
    """The caller of the current /mcp tool call: "agent-pod", "agent", the signed-in email, or
    "unknown" outside an authenticated request."""
    from app.vendor.mcp_oauth import current_token

    token = current_token()
    if token is None:
        return "unknown"
    if token.via == "api_key":
        return service_key_label(token.token) or "api-key"
    return token.email


def log_call(tool: str) -> None:
    """Log one tool call and who made it (no token, no arguments)."""
    log.info("mcp tool %s called by %s", tool, caller_label())
