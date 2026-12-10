"""Serve the built frontend and the API for the Playwright phone checks.

Fixture vault (a throwaway copy with tests/fixtures/e2e-extra laid over it, so phone-only
fixtures such as a diary day with long metadata don't change the backend tests' counts), a
throwaway data dir, dev login on, and the SPA from frontend/dist (run `pnpm build` first).
Playwright starts this itself (see frontend/playwright.config.js):

    uv run --project backend python scripts/e2e_server.py [port]   # repo root; default port 8791
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend" / "dist"

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8791
if not (DIST / "index.html").exists():
    sys.exit(f"{DIST} has no index.html; run `pnpm build` in frontend/ first")

vault = Path(tempfile.mkdtemp(prefix="knowledge-e2e-vault-")) / "vault"
shutil.copytree(ROOT / "tests" / "fixtures" / "vault", vault)
shutil.copytree(ROOT / "tests" / "fixtures" / "e2e-extra", vault, dirs_exist_ok=True)

defaults = {
    "KNOWLEDGE_ENV": "development",
    "KNOWLEDGE_VAULT_PATH": str(vault),
    "KNOWLEDGE_DATA_DIR": tempfile.mkdtemp(prefix="knowledge-e2e-"),
    "KNOWLEDGE_STATIC_DIR": str(DIST),
    "KNOWLEDGE_WATCH": "false",
    "KNOWLEDGE_DEV_LOGIN": "1",
    "KNOWLEDGE_OWNER_EMAIL": "owner@example.com",
    "KNOWLEDGE_ALLOWED_EMAILS": "viewer@example.com",
    "KNOWLEDGE_JWT_SECRET": "e2e-only-secret-not-for-production-use-at-all",
    "KNOWLEDGE_API_KEY_PEPPER": "e2e-only-pepper-not-for-production-use-at-all",
    "KNOWLEDGE_COOKIE_SECURE": "false",
    "KNOWLEDGE_PUBLIC_URL": f"http://127.0.0.1:{port}",
    "KNOWLEDGE_ALLOWED_ORIGINS": f"http://127.0.0.1:{port}",
    "KNOWLEDGE_GOOGLE_CLIENT_ID": "",
    "KNOWLEDGE_GOOGLE_CLIENT_SECRET": "",
    # The Raw area and the editor are switched on so the phone checks can visit them. Nothing
    # listens at this basic-memory URL: the e2e tests open the editor but never save.
    "KNOWLEDGE_RAW_DIR": str(ROOT / "tests" / "fixtures" / "raw"),
    "KNOWLEDGE_BASIC_MEMORY_URL": "http://127.0.0.1:9/mcp",
}
for key, value in defaults.items():
    os.environ.setdefault(key, value)

os.chdir(ROOT / "backend")
sys.path.insert(0, str(ROOT / "backend"))

import uvicorn

uvicorn.run("app.main:app", host="127.0.0.1", port=port, log_level="warning")
