"""Liveness endpoint used by the Docker healthcheck and the frontend."""

from __future__ import annotations

from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
async def health() -> dict:
    from app.index import status as index_status

    return {"status": "ok", "index": index_status()}
