"""The caller: who they are, their role and their effective scope."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.config import settings
from app.core.access import Principal
from app.dependencies import requires
from app.schemas import MeOut

router = APIRouter()


@router.get("/me", response_model=MeOut)
def me(principal: Principal = Depends(requires("me"))) -> MeOut:
    u = principal.user
    return MeOut(
        id=u.id,
        email=u.email,
        display_name=u.display_name,
        role=u.role,
        created_at=u.created_at,
        last_login_at=u.last_login_at,
        kind=principal.kind,
        api_key_scope=principal.api_key_scope,
        scope=principal.scope.as_dict(),
        editor_enabled=settings.editor_enabled,
        can_edit=principal.kind == "session" and u.role in ("owner", "editor"),
        raw_enabled=principal.is_owner and settings.raw_dir is not None,
        ambient_mode=settings.ambient_mode,
        demo_mode=settings.DEMO_MODE,
    )
