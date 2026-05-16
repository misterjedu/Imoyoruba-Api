from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Profile
from app.schemas.admin import (
    AdminUserListItem,
    AdminUserListResponse,
    AdminUserRolePatchResponse,
)
from app.security.permissions import validate_api_assignable_role


async def list_profiles_for_admin(
    session: AsyncSession,
    *,
    q: str | None,
    limit: int,
    offset: int,
) -> AdminUserListResponse:
    base = select(Profile)
    count_stmt = select(func.count()).select_from(Profile)
    if q and q.strip():
        term = f"%{q.strip().lower()}%"
        filt = or_(
            func.lower(Profile.display_name).like(term),
            func.lower(Profile.username).like(term),
        )
        base = base.where(filt)
        count_stmt = count_stmt.where(filt)

    total_res = await session.execute(count_stmt)
    total = int(total_res.scalar_one())

    base = base.order_by(Profile.created_at.desc()).limit(limit).offset(offset)
    result = await session.execute(base)
    rows = result.scalars().all()
    items = [
        AdminUserListItem(
            user_id=str(p.id),
            display_name=p.display_name,
            username=p.username,
            role=p.role,
            created_at=p.created_at,
        )
        for p in rows
    ]
    return AdminUserListResponse(items=items, total=total, limit=limit, offset=offset)


async def set_user_role(
    session: AsyncSession,
    target_user_id: UUID,
    new_role: str,
) -> AdminUserRolePatchResponse:
    role = validate_api_assignable_role(new_role)
    profile = await session.get(Profile, target_user_id)
    if not profile:
        from fastapi import HTTPException, status

        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="User profile not found")

    profile.role = role
    await session.flush()
    return AdminUserRolePatchResponse(
        user_id=str(profile.id),
        display_name=profile.display_name,
        username=profile.username,
        role=profile.role,
        created_at=profile.created_at,
    )
