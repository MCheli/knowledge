"""Authentication: Google sign-in, dev login, logout, login-page config."""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.core.oauth import is_google_configured, oauth_client
from app.core.security import create_access_token, decode_session_token
from app.db.base import get_db
from app.db.models import AllowedEmail, User
from app.dependencies import SESSION_COOKIE, clear_session_cookie, set_session_cookie
from app.schemas import DevLoginRequest, UserOut
from app.vendor.mcp_oauth import handle_google_callback_if_mcp

logger = logging.getLogger("knowledge.auth")

router = APIRouter()


def is_allowed(db: Session, email: str) -> bool:
    """Allowed = owner, KNOWLEDGE_ALLOWED_EMAILS, the in-app allowlist, or an existing user."""
    email = email.lower()
    if email in settings.allowed_emails:
        return True
    if db.scalar(select(AllowedEmail.id).where(AllowedEmail.email == email)) is not None:
        return True
    return db.scalar(select(User.id).where(User.email == email)) is not None


def upsert_user(
    db: Session, email: str, *, google_sub: str | None = None, display_name: str | None = None
) -> User:
    email = email.lower()
    user = None
    if google_sub:
        user = db.scalar(select(User).where(User.google_sub == google_sub))
    if user is None:
        user = db.scalar(select(User).where(User.email == email))
    if user is None:
        role = "owner" if email == settings.owner_email else "viewer"
        user = User(email=email, google_sub=google_sub, display_name=display_name, role=role)
        db.add(user)
    else:
        if google_sub and not user.google_sub:
            user.google_sub = google_sub
        if display_name and not user.display_name:
            user.display_name = display_name
    if email == settings.owner_email:
        user.role = "owner"  # the configured owner is always the owner
    user.last_login_at = datetime.now(UTC)
    db.flush()
    return user


@router.get("/config")
def auth_config() -> dict:
    """What the login page needs to know about this deployment."""
    return {
        "google_configured": is_google_configured(),
        "dev_login": settings.dev_login_enabled,
        "demo_mode": settings.DEMO_MODE,
        "demo_url": settings.DEMO_URL,
    }


@router.post("/demo", response_model=UserOut)
def demo_login(response: Response, db: Session = Depends(get_db)):
    """Public demo only: sign in as the made-up persona, no password. 404 everywhere else."""
    if not settings.DEMO_MODE:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    from app.demo import PERSONA_NAME

    user = upsert_user(db, settings.DEMO_USER_EMAIL, display_name=PERSONA_NAME)
    set_session_cookie(response, create_access_token(user.id))
    return UserOut.model_validate(user, from_attributes=True)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(response: Response) -> None:
    clear_session_cookie(response)


@router.post("/dev-login", response_model=UserOut)
def dev_login(payload: DevLoginRequest, response: Response, db: Session = Depends(get_db)):
    """Sign in as any allowed email without Google. Only with KNOWLEDGE_DEV_LOGIN=1 outside production."""
    if not settings.dev_login_enabled:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    email = payload.email.lower()
    if not is_allowed(db, email):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "That email is not on the allowlist")
    user = upsert_user(db, email)
    set_session_cookie(response, create_access_token(user.id))
    return UserOut.model_validate(user, from_attributes=True)


def _sign_in_failed(reason: str) -> RedirectResponse:
    """A JSON error is a dead end in a Home Screen web app; send the login page a reason."""
    return RedirectResponse(url=f"/login?error={reason}", status_code=status.HTTP_302_FOUND)


NEXT_SESSION_KEY = "next"


def safe_next(next_path: str | None) -> str:
    """The in-app path to land on after Google sign-in: same-origin paths only, else '/'.

    The login page passes the route the person asked for (for example /drift) as ?next=. An
    absolute URL, a protocol-relative '//host' or the login page itself falls back to Home.
    """
    if not next_path or not next_path.startswith("/"):
        return "/"
    if next_path.startswith(("//", "/\\")):
        return "/"
    if next_path == "/login" or next_path.startswith(("/login?", "/login/")):
        return "/"
    return next_path


def _pop_next(request: Request) -> str:
    """Take the stored return path out of the OAuth session cookie (falls back to Home)."""
    try:
        stored = request.session.pop(NEXT_SESSION_KEY, None)
    except AssertionError:  # SessionMiddleware not installed (unit tests on the bare router)
        stored = None
    return safe_next(stored)


@router.get("/google/login")
async def google_login(request: Request, next_path: str | None = Query(default=None, alias="next")):
    oauth = oauth_client()
    if oauth is None:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Google OAuth is not configured. Set KNOWLEDGE_GOOGLE_CLIENT_ID and "
            "KNOWLEDGE_GOOGLE_CLIENT_SECRET, then restart.",
        )
    # The return path rides along in the same signed session cookie Authlib uses for its state,
    # so the callback can send the person where they were going instead of always to Home.
    request.session[NEXT_SESSION_KEY] = safe_next(next_path)
    redirect_uri = settings.GOOGLE_REDIRECT_URI or str(request.url_for("google_callback"))
    return await oauth.google.authorize_redirect(request, redirect_uri)


@router.get("/google/callback", name="google_callback")
async def google_callback(request: Request, db: Session = Depends(get_db)):
    """Exchange the code, check the allowlist, upsert the user, set the session cookie.

    Success lands on the path stored by /google/login (the page the person asked for) or Home.
    Every failure redirects to /login?error=<reason> (google, unverified, not-allowed). A Home
    Screen web app on iOS can deliver the callback twice for one sign-in; if the second copy
    already carries a valid session it goes straight to the app.

    Google's return from a Notes MCP connector sign-in (same redirect URI) is finished by
    mcp_oauth first and never reaches Authlib.
    """
    if (mcp_response := await handle_google_callback_if_mcp(request)) is not None:
        return mcp_response
    oauth = oauth_client()
    if oauth is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Google OAuth is not configured.")
    next_path = _pop_next(request)
    try:
        token = await oauth.google.authorize_access_token(request)
    except Exception as exc:  # noqa: BLE001 - Authlib raises various subclasses
        existing = request.cookies.get(SESSION_COOKIE)
        if existing and decode_session_token(existing):
            return RedirectResponse(url=next_path, status_code=status.HTTP_302_FOUND)
        logger.warning("Google OAuth code exchange failed: %s: %s", type(exc).__name__, exc)
        return _sign_in_failed("google")

    userinfo = token.get("userinfo") or (await oauth.google.userinfo(token=token)) or {}
    sub = userinfo.get("sub")
    email = (userinfo.get("email") or "").lower()
    if not sub or not email:
        logger.warning("Google userinfo missing sub or email (keys: %s)", sorted(userinfo))
        return _sign_in_failed("google")
    if userinfo.get("email_verified") not in (True, "true"):
        logger.warning("Google sign-in refused: email not verified for sub %s", sub)
        return _sign_in_failed("unverified")
    if not is_allowed(db, email):
        logger.warning("Google sign-in refused: account not on the allowlist")
        return _sign_in_failed("not-allowed")

    user = upsert_user(db, email, google_sub=sub, display_name=userinfo.get("name"))
    redirect = RedirectResponse(url=next_path, status_code=status.HTTP_302_FOUND)
    set_session_cookie(redirect, create_access_token(user.id))
    return redirect
