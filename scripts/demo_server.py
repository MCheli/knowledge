"""Serve the public demo locally: demo mode, a freshly generated vault, the built frontend.

    uv run --project backend python scripts/demo_server.py [port]   # repo root; default port 8792

A throwaway data dir holds the generated vault (Claudius Banks's made-up notes) and the app
database, exactly as the demo container lays them out. Build the frontend first (pnpm build).
frontend/tests/e2e/demo.e2e.js drives it (E2E_DEMO=1 E2E_BASE_URL=http://127.0.0.1:8792).
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "frontend" / "dist"

port = int(sys.argv[1]) if len(sys.argv) > 1 else 8792
if not (DIST / "index.html").exists():
    sys.exit(f"{DIST} has no index.html; run `pnpm build` in frontend/ first")

data = Path(tempfile.mkdtemp(prefix="knowledge-demo-"))
for key in [k for k in os.environ if k.startswith("KNOWLEDGE_")]:
    del os.environ[key]  # nothing from a developer's .env or shell may leak into the demo
os.environ.update(
    {
        "KNOWLEDGE_ENV": "development",
        "KNOWLEDGE_DEMO_MODE": "true",
        "KNOWLEDGE_DATA_DIR": str(data),
        "KNOWLEDGE_VAULT_PATH": str(data / "vault"),
        "KNOWLEDGE_STATIC_DIR": str(DIST),
        "KNOWLEDGE_JWT_SECRET": "demo-local-secret-not-for-production-use",
        "KNOWLEDGE_API_KEY_PEPPER": "demo-local-pepper-not-for-production-use",
        "KNOWLEDGE_COOKIE_SECURE": "false",
        "KNOWLEDGE_PUBLIC_URL": f"http://127.0.0.1:{port}",
        "KNOWLEDGE_ALLOWED_ORIGINS": f"http://127.0.0.1:{port}",
        "KNOWLEDGE_SAVE_SETTLE_SECONDS": "2",
    }
)

os.chdir(ROOT / "backend")
sys.path.insert(0, str(ROOT / "backend"))

from app.services.demo_seed import reset_demo

reset_demo()

import uvicorn

uvicorn.run("app.main:app", host="127.0.0.1", port=port, log_level="warning")
