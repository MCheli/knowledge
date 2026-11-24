"""Owner administration: users, roles, allowlist, grants, ambient scope, access requests."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.config import settings
from app.core.access import (
    Principal,
    ambient_scope_setting,
    normalise_folder,
    save_ambient_scope,
)
from app.db.base import get_db
from app.db.models import AccessRequest, AllowedEmail, Grant, User
from app.dependencies import get_session_user, require_owner
from app.schemas import (
    AccessRequestApprove,
    AccessRequestCreate,
    AccessRequestOut,
    AllowlistAdd,
    AmbientScope,
    GrantCreate,
    GrantOut,
    RoleUpdate,
    UserWithGrants,
)

router = APIRouter()


def _user_out(u: User) -> UserWithGrants:
    return UserWithGrants(
        id=u.id,
        email=u.email,
        display_name=u.display_name,
        role=u.role,
        created_at=u.created_at,
        last_login_at=u.last_login_at,
        grants=[GrantOut(id=g.id, kind=g.kind, value=g.value) for g in u.grants],
    )


# --- users -----------------------------------------------------------------


@router.get("/users", response_model=list[UserWithGrants])
def list_users(_: Principal = Depends(require_owner), db: Session = Depends(get_db)):
    users = db.scalars(select(User).options(selectinload(User.grants)).order_by(User.id)).all()
    return [_user_out(u) for u in users]


@router.get("/users/allowlist")
def get_allowlist(_: Principal = Depends(require_owner), db: Session = Depends(get_db)):
    rows = db.scalars(select(AllowedEmail).order_by(AllowedEmail.email)).all()
    return {
        "env": sorted(settings.allowed_emails),
        "owner": settings.owner_email,
        "added": [{"id": r.id, "email": r.email, "added_by": r.added_by} for r in rows],
    }


@router.post("/users/allowlist", status_code=status.HTTP_201_CREATED)
def add_allowlist(
    payload: AllowlistAdd,
    principal: Principal = Depends(require_owner),
    db: Session = Depends(get_db),
):
    email = payload.email.lower()
    existing = db.scalar(select(AllowedEmail).where(AllowedEmail.email == email))
    if existing:
        return {"id": existing.id, "email": existing.email}
    row = AllowedEmail(email=email, added_by=principal.user.email)
    db.add(row)
    db.flush()
    return {"id": row.id, "email": row.email}


@router.delete("/users/allowlist/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_allowlist(
    entry_id: int, _: Principal = Depends(require_owner), db: Session = Depends(get_db)
) -> None:
    row = db.get(AllowedEmail, entry_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    db.delete(row)


@router.patch("/users/{user_id}", response_model=UserWithGrants)
def update_role(
    user_id: int,
    payload: RoleUpdate,
    principal: Principal = Depends(require_owner),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if user.id == principal.user.id and payload.role != "owner":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The owner cannot demote themselves")
    if user.email == settings.owner_email and payload.role != "owner":
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "KNOWLEDGE_OWNER_EMAIL stays the owner")
    user.role = payload.role
    db.flush()
    db.refresh(user)
    return _user_out(user)


@router.delete("/users/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_user(
    user_id: int, principal: Principal = Depends(require_owner), db: Session = Depends(get_db)
) -> None:
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    if user.id == principal.user.id:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "The owner cannot delete themselves")
    db.delete(user)


# --- grants ----------------------------------------------------------------


@router.post("/users/{user_id}/grants", response_model=UserWithGrants, status_code=201)
def add_grant(
    user_id: int,
    payload: GrantCreate,
    _: Principal = Depends(require_owner),
    db: Session = Depends(get_db),
):
    user = db.get(User, user_id)
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "User not found")
    value = normalise_folder(payload.value) if payload.kind == "folder" else payload.value.strip()
    if not value:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Empty grant value")
    exists = db.scalar(
        select(Grant).where(
            Grant.user_id == user.id, Grant.kind == payload.kind, Grant.value == value
        )
    )
    if exists is None:
        db.add(Grant(user_id=user.id, kind=payload.kind, value=value))
        db.flush()
    db.refresh(user)
    return _user_out(user)


@router.delete("/users/{user_id}/grants/{grant_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_grant(
    user_id: int,
    grant_id: int,
    _: Principal = Depends(require_owner),
    db: Session = Depends(get_db),
) -> None:
    grant = db.get(Grant, grant_id)
    if grant is None or grant.user_id != user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Grant not found")
    db.delete(grant)


# --- ambient scope ----------------------------------------------------------


@router.get("/settings/ambient-scope", response_model=AmbientScope)
def get_ambient_scope(_: Principal = Depends(require_owner), db: Session = Depends(get_db)):
    return AmbientScope(**ambient_scope_setting(db))


@router.put("/settings/ambient-scope", response_model=AmbientScope)
def put_ambient_scope(
    payload: AmbientScope, _: Principal = Depends(require_owner), db: Session = Depends(get_db)
):
    return AmbientScope(**save_ambient_scope(db, payload.model_dump()))


# --- access requests --------------------------------------------------------


@router.post("/access-requests", response_model=AccessRequestOut, status_code=201)
def request_access(
    payload: AccessRequestCreate,
    principal: Principal = Depends(get_session_user),
    db: Session = Depends(get_db),
):
    """Record a request for edit access. TODO: push a notification to ntfy when one arrives."""
    row = AccessRequest(user_id=principal.user.id, message=payload.message.strip())
    db.add(row)
    db.flush()
    return AccessRequestOut(
        id=row.id,
        user_id=row.user_id,
        email=principal.user.email,
        message=row.message,
        status=row.status,
        created_at=row.created_at,
    )


@router.get("/access-requests", response_model=list[AccessRequestOut])
def list_access_requests(_: Principal = Depends(require_owner), db: Session = Depends(get_db)):
    rows = db.scalars(
        select(AccessRequest)
        .options(selectinload(AccessRequest.user))
        .order_by(AccessRequest.id.desc())
    ).all()
    return [
        AccessRequestOut(
            id=r.id,
            user_id=r.user_id,
            email=r.user.email,
            message=r.message,
            status=r.status,
            created_at=r.created_at,
        )
        for r in rows
    ]


def _request_out(row: AccessRequest) -> AccessRequestOut:
    return AccessRequestOut(
        id=row.id,
        user_id=row.user_id,
        email=row.user.email,
        message=row.message,
        status=row.status,
        created_at=row.created_at,
    )


def _set_request_status(db: Session, request_id: int, new_status: str) -> AccessRequest:
    row = db.get(AccessRequest, request_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    row.status = new_status
    db.flush()
    return row


@router.post("/access-requests/{request_id}/resolve", response_model=AccessRequestOut)
def resolve_access_request(
    request_id: int, _: Principal = Depends(require_owner), db: Session = Depends(get_db)
):
    return _request_out(_set_request_status(db, request_id, "resolved"))


@router.post("/access-requests/{request_id}/dismiss", response_model=AccessRequestOut)
def dismiss_access_request(
    request_id: int, _: Principal = Depends(require_owner), db: Session = Depends(get_db)
):
    """Close the request without changing the user."""
    return _request_out(_set_request_status(db, request_id, "dismissed"))


@router.post("/access-requests/{request_id}/approve", response_model=AccessRequestOut)
def approve_access_request(
    request_id: int,
    payload: AccessRequestApprove,
    _: Principal = Depends(require_owner),
    db: Session = Depends(get_db),
):
    """Make the requester an editor (viewers only; the owner stays owner) and add one grant."""
    row = db.get(AccessRequest, request_id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Not found")
    user = row.user
    value = normalise_folder(payload.value) if payload.kind == "folder" else payload.value.strip()
    if not value:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Empty grant value")
    if user.role == "viewer":
        user.role = "editor"
    exists = db.scalar(
        select(Grant).where(
            Grant.user_id == user.id, Grant.kind == payload.kind, Grant.value == value
        )
    )
    if exists is None:
        db.add(Grant(user_id=user.id, kind=payload.kind, value=value))
    row.status = "approved"
    db.flush()
    return _request_out(row)
