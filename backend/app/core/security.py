"""JWT session helpers (httpOnly cookie)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import jwt

from app.config import settings


@dataclass(frozen=True)
class SessionToken:
    user_id: int
    issued_at: int
    expires_at: int
    auth_time: int  # when the user signed in; refreshes keep it


def _expiry(now: int, auth_time: int) -> int:
    return min(
        now + int(timedelta(days=settings.JWT_EXPIRE_DAYS).total_seconds()),
        auth_time + int(timedelta(days=settings.JWT_MAX_SESSION_DAYS).total_seconds()),
    )


def create_access_token(user_id: int, auth_time: int | None = None) -> str:
    now = int(datetime.now(UTC).timestamp())
    auth_time = now if auth_time is None else auth_time
    payload = {
        "sub": str(user_id),
        "iat": now,
        "exp": _expiry(now, auth_time),
        "auth_time": auth_time,
    }
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_session_token(token: str) -> SessionToken | None:
    """Return the token's claims, or None if invalid/expired."""
    try:
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])
        issued_at = int(payload["iat"])
        return SessionToken(
            user_id=int(payload["sub"]),
            issued_at=issued_at,
            expires_at=int(payload["exp"]),
            auth_time=int(payload.get("auth_time", issued_at)),
        )
    except (jwt.PyJWTError, ValueError, KeyError, TypeError):
        return None


def refreshed_access_token(session: SessionToken) -> str | None:
    """Return a renewed token for this session, or None if it isn't due or can't be extended."""
    now = int(datetime.now(UTC).timestamp())
    refresh_after = int(timedelta(hours=settings.JWT_REFRESH_AFTER_HOURS).total_seconds())
    if now - session.issued_at < refresh_after:
        return None
    if _expiry(now, session.auth_time) <= session.expires_at:
        return None  # already at the session's hard limit
    return create_access_token(session.user_id, auth_time=session.auth_time)
