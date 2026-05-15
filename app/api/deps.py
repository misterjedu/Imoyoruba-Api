from typing import Annotated, Optional
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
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
