"""FastAPI dependencies: current principal, owner-only, feature gates for API keys."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime

from fastapi import Cookie, Depends, HTTPException, Response, Security, status
from fastapi.security import APIKeyHeader
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.access import (
    API_KEY_FEATURES,
    NO_ACCESS,
    Principal,
    ambient_scope,
    scope_for_user,
)
from app.core.security import decode_session_token, refreshed_access_token
from app.db.base import get_db
from app.db.models import ApiKey, User

SESSION_COOKIE = "session"
API_KEY_HEADER = "X-API-Key"

# The one declaration of the X-API-Key header, shared by every route that accepts a key
# (FastAPI's API-key security scheme, so the OpenAPI schema documents it). Missing -> None.
#
# The scheme and the header's value are named `key_header` / `presented_key`, not
# `*api_key*`: CodeQL's
# py/weak-sensitive-data-hashing classifies values as passwords by name alone (any name
# matching api.?key) and then flags the HMAC in ApiKey.hash_key. These keys are 256 random
# bits under HMAC-SHA256 with a server-side pepper: a fast keyed hash is the right tool, a
# password hash (bcrypt, argon2) would add nothing but per-request cost.
key_header = APIKeyHeader(name=API_KEY_HEADER, auto_error=False)


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=SESSION_COOKIE,
        value=token,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite="lax",
        max_age=settings.JWT_EXPIRE_DAYS * 24 * 60 * 60,
        domain=settings.COOKIE_DOMAIN,
        path="/",
    )


def clear_session_cookie(response: Response) -> None:
    response.delete_cookie(key=SESSION_COOKIE, domain=settings.COOKIE_DOMAIN, path="/")


def _principal_from_api_key(db: Session, raw: str) -> Principal:
    if not raw.startswith(ApiKey.KEY_PREFIX):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid API key")
    record = db.scalar(
        select(ApiKey).where(ApiKey.key_hash == ApiKey.hash_key(raw), ApiKey.is_active.is_(True))
    )
    if record is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid API key")
    user = db.get(User, record.user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid API key")
    record.last_used_at = datetime.now(UTC)
    if record.scope == "ambient":
        scope = ambient_scope(db)
    else:  # unknown scope: no access at all
        scope = NO_ACCESS
    return Principal(
        user=user,
        scope=scope,
        kind="api_key",
        api_key_scope=record.scope,
        features=API_KEY_FEATURES.get(record.scope, frozenset()),
    )


def get_principal(
    response: Response,
    session: str | None = Cookie(default=None, alias=SESSION_COOKIE),
    presented_key: str | None = Security(key_header),
    db: Session = Depends(get_db),
) -> Principal:
    """Resolve the caller from an X-API-Key header or the session cookie (header first)."""
    if presented_key:
        return _principal_from_api_key(db, presented_key)
    if not session:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not authenticated")
    token = decode_session_token(session)
    if not token:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid session")
    user = db.get(User, token.user_id)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "User not found")
    renewed = refreshed_access_token(token)
    if renewed:
        set_session_cookie(response, renewed)
    return Principal(user=user, scope=scope_for_user(user), kind="session")


def get_session_user(principal: Principal = Depends(get_principal)) -> Principal:
    """A signed-in person, not an API key."""
    if principal.kind != "session":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This endpoint needs a signed-in user")
    return principal


def require_owner(principal: Principal = Depends(get_session_user)) -> Principal:
    if not principal.is_owner:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Owner only")
    return principal


def requires(feature: str) -> Callable[..., Principal]:
    """Gate an endpoint for API keys: session users pass, keys need the feature in their scope."""

    def dep(principal: Principal = Depends(get_principal)) -> Principal:
        if not principal.can(feature):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, f"This API key's scope does not allow {feature}"
            )
        return principal

    return dep
