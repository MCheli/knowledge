"""Owner-only operations on the index."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request

from app.core.access import Principal
from app.dependencies import require_owner
from app.index import status as index_status

router = APIRouter()


@router.post("/admin/rebuild")
def rebuild_index(request: Request, _: Principal = Depends(require_owner)):
    """Force a full rebuild of the index now (runs in the request's worker thread)."""
    request.app.state.watcher.rebuild()
    return {"ok": True, "index": index_status()}


@router.get("/admin/index")
def get_index_status(_: Principal = Depends(require_owner)):
    return index_status()
