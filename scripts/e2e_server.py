"""Serve the built frontend and the API for the Playwright phone checks.

Fixture vault, a throwaway data dir, dev login on, and the SPA from frontend/dist (run
`npm run build` first). Playwright starts this itself (see frontend/playwright.config.js):

    python3 scripts/e2e_server.py [port]        # from the repo root; default port 8791
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend" / "dist"

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8791
if not (DIST / "index.html").exists():
    sys.exit(f"{DIST} has no index.html; run `npm run build` in frontend/ first")

defaults = {
    "KNOWLEDGE_ENV": "development",
    "KNOWLEDGE_VAULT_PATH": str(ROOT / "tests" / "fixtures" / "vault"),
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
}
for key, value in defaults.items():
    os.environ.setdefault(key, value)

os.chdir(ROOT / "backend")
sys.path.insert(0, str(ROOT / "backend"))

import uvicorn

uvicorn.run("app.main:app", host="127.0.0.1", port=port, log_level="warning")
