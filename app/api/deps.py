from typing import Annotated, Optional
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Profile
from app.db.session import get_db
from app.security.permissions import (
    ENTRIES_APPROVE,
    SUPER_ADMIN,
    USERS_ASSIGN_ROLE,
    normalize_role,
    role_has_capability,
)
from app.services.auth import decode_access_token, ensure_profile

security = HTTPBearer(auto_error=False)


async def get_optional_user(
    credentials: Annotated[Optional[HTTPAuthorizationCredentials], Depends(security)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> Optional[UUID]:
    if not credentials:
        return None
    try:
        payload = decode_access_token(credentials.credentials)
    except Exception as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc
    sub = payload.get("sub")
    if not sub:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid token")
    meta = payload.get("user_metadata") or {}
    await ensure_profile(session, sub, meta.get("display_name"))
    return UUID(sub)


async def require_user(user_id: Annotated[Optional[UUID], Depends(get_optional_user)]) -> UUID:
    if not user_id:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    return user_id


async def get_current_profile(
    user_id: Annotated[UUID, Depends(require_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
) -> Profile:
    profile = await session.get(Profile, user_id)
    if profile:
        return profile
    return await ensure_profile(session, str(user_id))


async def require_super_admin(
    profile: Annotated[Profile, Depends(get_current_profile)],
) -> Profile:
    if normalize_role(profile.role) != SUPER_ADMIN:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Super admin access required",
        )
    return profile


async def require_moderator(
    profile: Annotated[Profile, Depends(get_current_profile)],
) -> Profile:
    if not role_has_capability(profile.role, ENTRIES_APPROVE):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Moderator access required",
        )
    return profile


async def require_admin_or_super(
    profile: Annotated[Profile, Depends(get_current_profile)],
) -> Profile:
    if not role_has_capability(profile.role, USERS_ASSIGN_ROLE):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            detail="Admin access required",
        )
    return profile
