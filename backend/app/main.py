"""FastAPI application entry point."""

from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.sessions import SessionMiddleware

from app.config import check_production_settings, settings
from app.connector.server import mount_connector
from app.core.headers import SecurityHeadersMiddleware
from app.demo import DemoGuardMiddleware
from app.routers import admin, api_keys, auth, editor, graph, health, me, notes, raw, users

logger = logging.getLogger("knowledge")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s :: %(message)s",
)


def _check_demo() -> None:
    """Demo mode fails closed: wrong settings, a real vault or real users stop startup."""
    from app.db.base import session_factory
    from app.demo import check_demo_database, check_demo_settings, check_demo_vault

    check_demo_settings()
    check_demo_vault()
    with session_factory()() as db:
        check_demo_database(db)
    logger.info("Demo mode: sandbox vault, visitors sign in as %s.", settings.DEMO_USER_EMAIL)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    errors, warnings = check_production_settings(settings)
    for warning in warnings:
        logger.warning("Insecure production setting: %s", warning)
    if errors:  # fail closed: refuse to serve with public secrets
        for error in errors:
            logger.error("INSECURE PRODUCTION SETTING: %s", error)
        raise RuntimeError("FATAL: insecure production settings: " + " ".join(errors))
    settings.data_dir.mkdir(parents=True, exist_ok=True)
    logger.info("Vault: %s; data dir: %s", settings.vault_path, settings.data_dir)
    if not settings.vault_path.is_dir():
        raise RuntimeError(f"FATAL: KNOWLEDGE_VAULT_PATH {settings.vault_path} is not a directory")

    from app.db.base import init_db
    from app.index.builder import build_index
    from app.index.watcher import VaultWatcher

    init_db()
    if settings.DEMO_MODE:
        _check_demo()  # raises → the server refuses to start
    build_index(settings.vault_path, settings.data_dir)
    watcher = VaultWatcher(settings.vault_path, settings.data_dir, settings.WATCH_DEBOUNCE_MS)
    _app.state.watcher = watcher
    if settings.WATCH:
        watcher.start()
    try:
        yield
    finally:
        watcher.stop()


app = FastAPI(
    title="Knowledge",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/api/docs" if settings.docs_enabled else None,
    openapi_url="/api/openapi.json" if settings.docs_enabled else None,
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Authlib stores OAuth state across the Google round-trip in this signed cookie. Its name differs
# from the JWT session cookie ('session') so Starlette never overwrites the JWT.
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.JWT_SECRET,
    session_cookie="knowledge_oauth_state",
    https_only=settings.COOKIE_SECURE,
    same_site="lax",
)
app.add_middleware(SecurityHeadersMiddleware)
# Public demo: only the editor and sign-in may write. A no-op unless KNOWLEDGE_DEMO_MODE is set.
app.add_middleware(DemoGuardMiddleware)


@app.exception_handler(Exception)
async def _unhandled(_request: Request, exc: Exception):
    logger.exception("Unhandled error: %s", exc)
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


app.include_router(health.router, prefix="/api", tags=["health"])
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(me.router, prefix="/api", tags=["me"])
app.include_router(users.router, prefix="/api", tags=["users"])
app.include_router(api_keys.router, prefix="/api/api-keys", tags=["api-keys"])
# The editor's GET /notes/{path}/raw must be matched before the reader's GET /notes/{path}.
app.include_router(editor.router, prefix="/api", tags=["editor"])
app.include_router(notes.router, prefix="/api", tags=["notes"])
app.include_router(graph.router, prefix="/api", tags=["graph"])
app.include_router(admin.router, prefix="/api", tags=["admin"])
# Owner-only, read-only, never indexed; hidden from the schema like it is from everyone else.
app.include_router(raw.router, prefix="/api", tags=["raw"], include_in_schema=False)

# The Notes MCP connector (/mcp, OAuth metadata, /register, /authorize, /token, /revoke,
# /consent). mount_mcp puts its routes in front of everything; it must also run before the SPA
# catch-all below is declared, so the catch-all never sees those paths.
mount_connector(app)


# Kept out of search indexes by the X-Robots-Tag header and the index.html meta tag. Crawling
# stays allowed on purpose so crawlers can see that noindex and drop pages they already have.
ROBOTS_TXT = "User-agent: *\nDisallow:\n"


@app.get("/robots.txt", include_in_schema=False)
async def robots_txt():
    return PlainTextResponse(ROBOTS_TXT)


@app.get("/sitemap.xml", include_in_schema=False)
async def sitemap_xml():
    return PlainTextResponse("Not found\n", status_code=404)


# Static frontend (production build copied to /app/static by the Dockerfile).
STATIC_DIR = Path(os.environ.get("KNOWLEDGE_STATIC_DIR", "/app/static"))


def static_file(static_dir: Path, full_path: str) -> Path | None:
    """Return the file under static_dir that full_path names, or None.

    The path arrives percent-decoded, so "..%2f" must not be allowed to escape the directory.
    """
    root = static_dir.resolve()
    try:
        candidate = (root / full_path).resolve()
    except (OSError, ValueError):  # e.g. an embedded NUL byte
        return None
    if candidate.is_relative_to(root) and candidate.is_file():
        return candidate
    return None


# A deploy must reach an installed Home Screen web app: the HTML and the manifest are always
# revalidated, so they never name an old build. Vite hashes everything under /assets, so a file
# there never changes and may be kept for a year. Without a header, browsers guess a lifetime
# from Last-Modified and can show the old HTML for hours.
NO_CACHE = "no-cache"
IMMUTABLE = "public, max-age=31536000, immutable"
_REVALIDATED_FILES = {"index.html", "manifest.webmanifest"}


def cache_control(file: Path) -> str | None:
    """The Cache-Control for a file the SPA fallback serves; None leaves it to the edge."""
    return NO_CACHE if file.name in _REVALIDATED_FILES else None


class HashedAssets(StaticFiles):
    """/assets: content-hashed build output, cached as immutable."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        if response.status_code in (200, 304):
            response.headers["Cache-Control"] = IMMUTABLE
        return response


def mount_spa(target: FastAPI, static_dir: Path) -> None:
    assets_dir = static_dir / "assets"
    if assets_dir.exists():
        target.mount("/assets", HashedAssets(directory=assets_dir), name="assets")

    @target.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str):
        if full_path.startswith("api/"):
            return JSONResponse(status_code=404, content={"detail": "Not found"})
        file = static_file(static_dir, full_path) or static_dir / "index.html"
        headers = {"Cache-Control": value} if (value := cache_control(file)) else None
        return FileResponse(file, headers=headers)


if STATIC_DIR.exists() and (STATIC_DIR / "index.html").exists():
    mount_spa(app, STATIC_DIR)
else:
    logger.info("Static dir %s missing or empty; SPA not mounted (dev mode).", STATIC_DIR)
