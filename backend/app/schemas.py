"""Request/response models."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, EmailStr, Field


class UserOut(BaseModel):
    id: int
    email: str
    display_name: str | None = None
    role: str
    created_at: datetime | None = None
    last_login_at: datetime | None = None


class GrantOut(BaseModel):
    id: int
    kind: str
    value: str


class UserWithGrants(UserOut):
    grants: list[GrantOut] = Field(default_factory=list)


class MeOut(UserOut):
    kind: str
    api_key_scope: str | None = None
    scope: dict[str, Any]
    # The editor: configured on this deployment, and allowed for this caller's role.
    editor_enabled: bool = False
    can_edit: bool = False
    # The Raw area: the raw folder is mounted and the caller is the owner's session.
    raw_enabled: bool = False
    # The ambient display's default fly-through mode (KNOWLEDGE_AMBIENT_MODE), if set.
    ambient_mode: str | None = None
    # The public demo (KNOWLEDGE_DEMO_MODE): made-up notes, users and keys turned off.
    demo_mode: bool = False


class DevLoginRequest(BaseModel):
    email: EmailStr


class RoleUpdate(BaseModel):
    role: Literal["owner", "editor", "viewer"]


class AllowlistAdd(BaseModel):
    email: EmailStr


class GrantCreate(BaseModel):
    kind: Literal["map", "folder"]
    value: str = Field(min_length=1, max_length=255)


class ApiKeyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    scope: Literal["ambient"] = "ambient"


class ApiKeyOut(BaseModel):
    id: int
    name: str
    scope: str
    key_prefix: str
    is_active: bool
    last_used_at: datetime | None = None
    created_at: datetime | None = None


class ApiKeyCreated(ApiKeyOut):
    key: str


class AccessRequestCreate(BaseModel):
    message: str = Field(default="", max_length=2000)


class AccessRequestOut(BaseModel):
    id: int
    user_id: int
    email: str
    message: str
    status: str
    created_at: datetime | None = None


class AccessRequestApprove(BaseModel):
    """Approve a request: make the user an editor and give them one grant."""

    kind: Literal["map", "folder"] = "folder"
    value: str = Field(min_length=1, max_length=255)


class NoteSaveIn(BaseModel):
    """Save a note. Either the whole `text`, or `front_matter` and/or `body` (missing parts are
    kept from the current file). `base_hash` is the hash the client loaded; a changed file
    answers 409 with the current text."""

    base_hash: str | None = Field(default=None, max_length=64)
    front_matter: dict[str, Any] | None = None
    body: str | None = Field(default=None, max_length=2_000_000)
    text: str | None = Field(default=None, max_length=2_000_000)


class NoteCreateIn(BaseModel):
    folder: str = Field(min_length=1, max_length=255)
    title: str = Field(min_length=1, max_length=200)
    type: str | None = Field(default=None, max_length=64)
    maps: list[str] = Field(default_factory=list)
    front_matter: dict[str, Any] = Field(default_factory=dict)
    body: str | None = Field(default=None, max_length=2_000_000)


class NoteAppendIn(BaseModel):
    content: str = Field(min_length=1, max_length=200_000)
    section: str | None = Field(default=None, max_length=200)
    base_hash: str | None = Field(default=None, max_length=64)


class AmbientScope(BaseModel):
    folders: list[str] = Field(default_factory=list)
    maps: list[str] = Field(default_factory=list)
    exclude_maps: list[str] = Field(default_factory=list)


class LayoutIn(BaseModel):
    positions: dict[str, list[float]]
