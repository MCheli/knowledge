"""Google OAuth client (Authlib-based).

The auth router calls into this module to start the OAuth redirect and to exchange the callback
`code` for a verified userinfo payload. Only email, email_verified, sub and name are used.

If KNOWLEDGE_GOOGLE_CLIENT_ID / SECRET aren't set, `oauth_client()` returns None and the
Google routes return 503.
"""

from __future__ import annotations

from authlib.integrations.starlette_client import OAuth

from app.config import settings

_GOOGLE_CONF_URL = "https://accounts.google.com/.well-known/openid-configuration"

_oauth: OAuth | None = None


def is_google_configured() -> bool:
    return bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)


def oauth_client() -> OAuth | None:
    """Lazily build (and memoize) the Authlib OAuth registry; None without credentials."""
    global _oauth
    if not is_google_configured():
        return None
    if _oauth is not None:
        return _oauth
    oauth = OAuth()
    oauth.register(
        name="google",
        client_id=settings.GOOGLE_CLIENT_ID,
        client_secret=settings.GOOGLE_CLIENT_SECRET,
        server_metadata_url=_GOOGLE_CONF_URL,
        # Pick the Google account each time instead of silently reusing one.
        client_kwargs={"scope": "openid email profile", "prompt": "select_account"},
    )
    _oauth = oauth
    return _oauth
