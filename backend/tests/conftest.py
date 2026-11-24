"""Test configuration: point the app at the synthetic fixture vault and a temp data dir."""

from __future__ import annotations

import os
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_VAULT = REPO_ROOT / "tests" / "fixtures" / "vault"

_data_dir = tempfile.mkdtemp(prefix="knowledge-test-")
os.environ["KNOWLEDGE_ENV"] = "test"
os.environ["KNOWLEDGE_VAULT_PATH"] = str(FIXTURE_VAULT)
os.environ["KNOWLEDGE_DATA_DIR"] = _data_dir
os.environ["KNOWLEDGE_WATCH"] = "false"
os.environ["KNOWLEDGE_DEV_LOGIN"] = "1"
os.environ["KNOWLEDGE_OWNER_EMAIL"] = "owner@example.com"
os.environ["KNOWLEDGE_ALLOWED_EMAILS"] = "viewer@example.com,editor@example.com"
os.environ["KNOWLEDGE_JWT_SECRET"] = "test-secret-not-for-production-use-at-all"
os.environ["KNOWLEDGE_API_KEY_PEPPER"] = "test-pepper-not-for-production-use-at-all"
os.environ["KNOWLEDGE_COOKIE_SECURE"] = "false"
