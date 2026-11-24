"""The graph for the 3D view, and the owner-saved layout. Contract: docs/api-graph.md."""

from __future__ import annotations

import json
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.access import Principal
from app.db.base import get_db
from app.db.models import GraphLayout
from app.dependencies import require_owner, requires
from app.index.db import reader
from app.schemas import LayoutIn
from app.services import queries

router = APIRouter()


@router.get("/graph")
def get_graph(
    scope: str = Query(default="default", pattern="^(default|knowledge|all)$"),
    include_diary: bool = False,
    principal: Principal = Depends(requires("graph")),
):
    with reader() as conn:
        return queries.graph(conn, principal.scope, graph_scope=scope, include_diary=include_diary)


@router.get("/graph/layout")
def get_layout(
    scope: str = Query(default="default", pattern="^(default|knowledge|all)$"),
    principal: Principal = Depends(requires("layout:read")),
    db: Session = Depends(get_db),
):
    """Saved 3D positions keyed by node id, filtered to the nodes the caller may see."""
    row = db.get(GraphLayout, scope)
    if row is None:
        return {"scope": scope, "positions": {}, "updated_at": None, "node_count": 0}
    positions: dict[str, list[float]] = json.loads(row.positions)
    if not principal.scope.all:
        with reader() as conn:
            visible = {
                n["id"] for n in queries.graph(conn, principal.scope, graph_scope=scope)["nodes"]
            }
        positions = {k: v for k, v in positions.items() if k in visible}
    return {
        "scope": scope,
        "positions": positions,
        "updated_at": row.updated_at.isoformat() if row.updated_at else None,
        "node_count": row.node_count,
    }


@router.put("/graph/layout")
def put_layout(
    payload: LayoutIn,
    scope: str = Query(default="default", pattern="^(default|knowledge|all)$"),
    principal: Principal = Depends(require_owner),
    db: Session = Depends(get_db),
):
    for node_id, pos in payload.positions.items():
        if len(pos) != 3:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT, f"position for {node_id} must be [x, y, z]"
            )
    row = db.get(GraphLayout, scope)
    if row is None:
        row = GraphLayout(scope=scope, positions="{}")
        db.add(row)
    row.positions = json.dumps(payload.positions)
    row.node_count = len(payload.positions)
    row.updated_by = principal.user.email
    row.updated_at = datetime.now(UTC)
    db.flush()
    return {
        "scope": scope,
        "node_count": row.node_count,
        "updated_at": row.updated_at.isoformat(),
    }
