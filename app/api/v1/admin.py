from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_admin_or_super
from app.db.models import Profile
from app.schemas.admin import (
    AdminEntryBulkDeleteRequest,
    AdminEntryBulkDeleteResponse,
    AdminEntryListResponse,
    AdminUserListResponse,
    AdminUserRolePatchRequest,
    AdminUserRolePatchResponse,
)
from app.services.admin_users import list_profiles_for_admin, set_user_role
from app.services.entries import bulk_delete_entries_for_admin, list_entries_for_admin

router = APIRouter(prefix="/admin", tags=["admin"])


@router.get("/domains/{domain_slug}/entries", response_model=AdminEntryListResponse)
async def admin_list_entries(
    domain_slug: str,
    session: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[Profile, Depends(require_admin_or_super)],
    q: str | None = Query(default=None, description="Search entry text or slug"),
    limit: int = Query(default=50, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
) -> AdminEntryListResponse:
    return await list_entries_for_admin(session, domain_slug, q=q, limit=limit, offset=offset)


@router.post("/domains/{domain_slug}/entries/bulk-delete", response_model=AdminEntryBulkDeleteResponse)
async def admin_bulk_delete_entries(
    domain_slug: str,
    payload: AdminEntryBulkDeleteRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[Profile, Depends(require_admin_or_super)],
) -> AdminEntryBulkDeleteResponse:
    return await bulk_delete_entries_for_admin(session, domain_slug, slugs=payload.slugs)


@router.get("/users", response_model=AdminUserListResponse)
async def admin_list_users(
    session: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[Profile, Depends(require_admin_or_super)],
    q: str | None = Query(default=None, description="Search display_name or username"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> AdminUserListResponse:
    return await list_profiles_for_admin(session, q=q, limit=limit, offset=offset)


@router.patch("/users/{user_id}/role", response_model=AdminUserRolePatchResponse)
async def admin_patch_user_role(
    user_id: UUID,
    payload: AdminUserRolePatchRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
    _: Annotated[Profile, Depends(require_admin_or_super)],
) -> AdminUserRolePatchResponse:
    return await set_user_role(session, user_id, payload.role)
