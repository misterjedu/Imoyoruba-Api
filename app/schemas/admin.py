from datetime import datetime

from pydantic import BaseModel, Field


class AdminEntryListItem(BaseModel):
    slug: str
    text: str
    updated_at: datetime | None = None


class AdminEntryListResponse(BaseModel):
    items: list[AdminEntryListItem]
    total: int
    limit: int
    offset: int


class AdminEntryBulkDeleteRequest(BaseModel):
    slugs: list[str] = Field(min_length=1, max_length=100)


class AdminEntryBulkDeleteResponse(BaseModel):
    deleted_count: int


class AdminUserListItem(BaseModel):
    user_id: str
    display_name: str | None
    username: str | None
    role: str
    created_at: datetime


class AdminUserListResponse(BaseModel):
    items: list[AdminUserListItem]
    total: int
    limit: int
    offset: int


class AdminUserRolePatchRequest(BaseModel):
    role: str = Field(min_length=1, max_length=32)


class AdminUserRolePatchResponse(BaseModel):
    user_id: str
    display_name: str | None
    username: str | None
    role: str
    created_at: datetime
