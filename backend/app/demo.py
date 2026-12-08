"""Public demo mode (KNOWLEDGE_DEMO_MODE=true): knowledge-demo.markcheli.com.

The demo is its own deployment. Its vault is generated on every start from made-up notes about
Claudius Banks (app/services/demo_seed.py) into the demo's own data volume, so a nightly restart
puts it back the way it was. Anyone may look, and anyone may edit: the editor writes straight
into that sandbox vault instead of going through basic-memory. These layers keep it that way:

1. `check_demo_settings` refuses to start with Google sign-in, the dev login, an owner or
   allowlist, basic-memory, or a raw folder configured, so the demo has no setting that could
   point it at Mark's notes or let a real account in.
2. `check_demo_vault` refuses a vault without the seed's marker file, so the sandbox writer can
   never be pointed at a real vault, and `check_demo_database` refuses an app database holding
   anyone but the demo persona.
3. `DemoGuardMiddleware` refuses every POST/PUT/PATCH/DELETE except `ALLOWED_WRITES` (signing in
   as the persona, signing out, the three editor writes and the graph layout). Users, grants,
   API keys and admin actions are refused without anyone remembering to list them.
4. `SandboxWriter` bounds what visitors can write: note size, note count and total size.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path
from typing import Any

from fastapi import Request
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.middleware.base import BaseHTTPMiddleware

from app.config import settings
from app.services.basic_memory import (
    ALREADY_EXISTS,
    INVALID_ARGUMENTS,
    NOT_FOUND,
    UNSUPPORTED,
    BasicMemoryError,
    NoteChange,
)

logger = logging.getLogger("knowledge.demo")

SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
DEMO_EMAIL_DOMAIN = "@knowledge.dev"
PERSONA_NAME = "Claudius Banks"
# Written by the seed at the vault root. The sandbox writer refuses any vault without it.
DEMO_MARKER = ".knowledge-demo"
READ_ONLY_DETAIL = (
    "This is the public demo with made-up notes. Browsing and editing notes work; "
    "this action is turned off."
)

# Full paths. Everything else that writes is refused.
ALLOWED_WRITES = [
    ("POST", re.compile(r"^/api/auth/(demo|logout)$")),
    ("POST", re.compile(r"^/api/notes$")),
    ("PUT", re.compile(r"^/api/notes/.+$")),
    ("POST", re.compile(r"^/api/notes/.+/append$")),
    ("PUT", re.compile(r"^/api/graph/layout$")),
]

# What visitors may write in total before the next nightly rebuild.
MAX_NOTE_BYTES = 100_000
MAX_NOTES = 1_000
MAX_VAULT_BYTES = 20_000_000


def write_allowed(method: str, path: str) -> bool:
    method = method.upper()
    if method in SAFE_METHODS:
        return True
    return any(m == method and p.match(path) for m, p in ALLOWED_WRITES)


class DemoGuardMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if settings.DEMO_MODE and not write_allowed(request.method, request.url.path):
            return JSONResponse({"detail": READ_ONLY_DETAIL, "demo": True}, status_code=403)
        return await call_next(request)


# ---------------------------------------------------------------------------
# Startup checks (fail closed)
# ---------------------------------------------------------------------------


def check_demo_settings() -> None:
    s = settings
    problems = []
    if s.GOOGLE_CLIENT_ID or s.GOOGLE_CLIENT_SECRET:
        problems.append("Google sign-in is configured (KNOWLEDGE_GOOGLE_*)")
    if s.DEV_LOGIN:
        problems.append("the dev login is on (KNOWLEDGE_DEV_LOGIN)")
    if s.OWNER_EMAIL or s.ALLOWED_EMAILS.strip():
        problems.append("an owner or allowlist is set (KNOWLEDGE_OWNER_EMAIL/ALLOWED_EMAILS)")
    if s.BASIC_MEMORY_URL:
        problems.append("basic-memory is configured (KNOWLEDGE_BASIC_MEMORY_URL)")
    if s.RAW_DIR or s.RAW_WORK_DIR:
        problems.append("a raw folder is configured (KNOWLEDGE_RAW_DIR/RAW_WORK_DIR)")
    if not s.DEMO_USER_EMAIL.lower().endswith(DEMO_EMAIL_DOMAIN):
        problems.append(f"KNOWLEDGE_DEMO_USER_EMAIL is not a {DEMO_EMAIL_DOMAIN} persona")
    if not s.vault_path.is_relative_to(s.data_dir):
        problems.append("the vault is not inside the demo's own data dir")
    if problems:
        raise RuntimeError(
            "FATAL: demo mode refuses to start: " + "; ".join(problems) + ". The demo runs on "
            "its generated vault only and visitors sign in as the demo persona."
        )


def check_demo_vault(vault: Path | None = None) -> None:
    vault = vault or settings.vault_path
    if not (vault / DEMO_MARKER).is_file():
        raise RuntimeError(
            f"FATAL: demo mode needs the generated demo vault ({vault} has no {DEMO_MARKER}). "
            "Run `python -m app.services.demo_seed --reset`."
        )


def check_demo_database(db: Session) -> None:
    """Refuse to serve a database that holds anyone but demo personas."""
    from app.db.models import User

    real = db.scalar(select(User.id).where(~User.email.endswith(DEMO_EMAIL_DOMAIN)).limit(1))
    if real is not None:
        raise RuntimeError(
            "FATAL: demo mode is pointed at an app database with real users. "
            "The demo must run on its own data volume."
        )


# ---------------------------------------------------------------------------
# The sandbox writer: the demo's stand-in for basic-memory
# ---------------------------------------------------------------------------


_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")


def _headings(lines: list[str]) -> list[tuple[int, str, int]]:
    """[(level, heading, line index)] for every ATX heading outside code fences."""
    out = []
    fence = False
    for i, line in enumerate(lines):
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
            continue
        if fence:
            continue
        m = _HEADING_RE.match(line)
        if m:
            out.append((len(m.group(1)), m.group(2).strip(), i))
    return out


class SandboxWriter:
    """Writes notes straight into the demo vault, with the client interface the editor uses.

    Only `write_note` and `edit_note` (append, replace_section) are needed. Every write checks
    the vault still carries the demo marker, stays inside it and stays within the demo's limits.
    """

    configured = True

    def __init__(self, vault: Path | None = None) -> None:
        self.vault = (vault or settings.vault_path).resolve()

    def _file(self, path: str) -> Path:
        check_demo_vault(self.vault)
        file = (self.vault / path).resolve()
        if not file.is_relative_to(self.vault) or file.suffix != ".md":
            raise BasicMemoryError(INVALID_ARGUMENTS, f"Invalid note path: {path}")
        return file

    def _check_limits(self, file: Path, text: str) -> None:
        size = len(text.encode("utf-8"))
        if size > MAX_NOTE_BYTES:
            raise BasicMemoryError(
                INVALID_ARGUMENTS,
                f"Notes in the demo are limited to {MAX_NOTE_BYTES // 1000} KB.",
            )
        files = [f for f in self.vault.rglob("*.md") if f != file]
        if not file.exists() and len(files) >= MAX_NOTES:
            raise BasicMemoryError(
                UNSUPPORTED, "The demo vault is full for today. It is rebuilt every night."
            )
        total = sum(f.stat().st_size for f in files) + size
        if total > MAX_VAULT_BYTES:
            raise BasicMemoryError(
                UNSUPPORTED, "The demo vault is full for today. It is rebuilt every night."
            )

    def _write(self, action: str, path: str, file: Path, text: str) -> NoteChange:
        self._check_limits(file, text)
        file.parent.mkdir(parents=True, exist_ok=True)
        tmp = file.with_name(f".{file.name}.tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(file)
        logger.info("Demo %s %s (%d bytes)", action, path, len(text))
        return NoteChange(action=action, file_path=path, title=None, permalink=None, checksum=None)

    async def write_note(self, path: str, content: str, *, overwrite: bool) -> NoteChange:
        file = self._file(path)
        exists = file.exists()
        if exists and not overwrite:
            raise BasicMemoryError(ALREADY_EXISTS, f"A note already exists at '{path}'.")
        return self._write("updated" if exists else "created", path, file, content)

    async def edit_note(
        self,
        path: str,
        command: str,
        *,
        content: str | None = None,
        section: str | None = None,
        metadata: dict[str, Any] | None = None,
        replace_subsections: bool = True,
    ) -> NoteChange:
        file = self._file(path)
        if not file.exists():
            raise BasicMemoryError(NOT_FOUND, f"Note not found: '{path}'.")
        text = file.read_text(encoding="utf-8")
        if command == "append":
            text = text.rstrip("\n") + "\n" + (content or "") + "\n"
        elif command == "replace_section" and section:
            lines = text.split("\n")
            heads = _headings(lines)
            wanted = section.strip().lstrip("#").strip().lower()
            hits = [h for h in heads if h[1].lower() == wanted]
            if len(hits) != 1:
                raise BasicMemoryError(NOT_FOUND, f"Section '{section}' not found in '{path}'.")
            level, _, start = hits[0]
            end = len(lines)
            for lvl, _, idx in heads:
                if idx > start and (lvl <= level or not replace_subsections):
                    end = idx
                    break
            new = (content or "").strip("\n").split("\n")
            lines[start + 1 : end] = ["", *new, ""]
            text = "\n".join(lines)
        else:
            raise BasicMemoryError(UNSUPPORTED, f"The demo does not support '{command}'.")
        return self._write("edited", path, file, text)
