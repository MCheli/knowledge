"""Write the public demo's vault (Claudius Banks's made-up notes) into an empty folder.

    uv run --project backend python scripts/make_demo_vault.py --out /tmp/demo-vault
    uv run --project backend python scripts/make_demo_vault.py --out /tmp/demo-vault --today 2026-07-10

The same generator the demo container runs on every start (backend/app/services/demo_seed.py).
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.services.demo_seed import main

if __name__ == "__main__":
    main()
