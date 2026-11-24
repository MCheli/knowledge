"""API keys (kn_...), owner-managed. The raw key is shown once, at creation."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.access import Principal
from app.db.base import get_db
from app.db.models import ApiKey
from app.dependencies import require_owner
from app.schemas import ApiKeyCreate, ApiKeyCreated, ApiKeyOut

router = APIRouter()


def _out(k: ApiKey) -> ApiKeyOut:
    return ApiKeyOut(
        id=k.id,
        name=k.name,
        scope=k.scope,
        key_prefix=k.key_prefix,
        is_active=k.is_active,
        last_used_at=k.last_used_at,
        created_at=k.created_at,
    )


@router.get("", response_model=list[ApiKeyOut])
def list_api_keys(_: Principal = Depends(require_owner), db: Session = Depends(get_db)):
    rows = db.scalars(select(ApiKey).order_by(ApiKey.created_at.desc())).all()
    return [_out(k) for k in rows]


@router.post("", response_model=ApiKeyCreated, status_code=status.HTTP_201_CREATED)
def create_api_key(
    payload: ApiKeyCreate,
    principal: Principal = Depends(require_owner),
    db: Session = Depends(get_db),
):
    raw = ApiKey.generate_key()
    record = ApiKey(
        user_id=principal.user.id,
        name=payload.name.strip(),
        scope=payload.scope,
        key_prefix=raw[:10],
        key_hash=ApiKey.hash_key(raw),
    )
    db.add(record)
    db.flush()
    return ApiKeyCreated(**_out(record).model_dump(), key=raw)


@router.delete("/{key_id}", status_code=status.HTTP_204_NO_CONTENT)
def revoke_api_key(
    key_id: int, _: Principal = Depends(require_owner), db: Session = Depends(get_db)
) -> None:
    record = db.get(ApiKey, key_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "API key not found")
    db.delete(record)
