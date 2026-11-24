"""The SQLite index over the vault. Filled in by the indexer; this module exposes its status."""

from __future__ import annotations

from datetime import datetime
from typing import Any

_status: dict[str, Any] = {"built": False}


def status() -> dict[str, Any]:
    return dict(_status)


def set_status(**fields: Any) -> None:
    _status.update(fields)
    _status["updated_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
