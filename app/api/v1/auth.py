from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_db, require_user
from app.db.models import Profile
from app.schemas.auth import (
    AuthResponse,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RefreshRequest,
    RegisterRequest,
    RegisterResponse,
    ResetPasswordRequest,
)
from app.schemas.profile import MeProfileResponse, ProfileDashboardResponse, ProfileUpdateRequest
from app.services.auth import SupabaseAuthService, ensure_profile
from app.services.profile_dashboard import get_profile_dashboard, patch_me_profile, profile_to_me

router = APIRouter(prefix="/auth", tags=["auth"])
auth_service = SupabaseAuthService()


@router.post("/register", response_model=RegisterResponse)
async def register(
    payload: RegisterRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> RegisterResponse:
    result = await auth_service.register(payload)
    await ensure_profile(session, result.user_id, payload.display_name)
    return result


@router.post("/login", response_model=AuthResponse)
async def login(
    payload: LoginRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
) -> AuthResponse:
    result = await auth_service.login(payload)
    await ensure_profile(session, result.user_id)
    return result


@router.post("/refresh", response_model=AuthResponse)
async def refresh(payload: RefreshRequest) -> AuthResponse:
    return await auth_service.refresh(payload)


@router.post("/forgot-password", response_model=MessageResponse)
async def forgot_password(payload: ForgotPasswordRequest) -> MessageResponse:
    return await auth_service.forgot_password(payload)


@router.post("/reset-password", response_model=MessageResponse)
async def reset_password(payload: ResetPasswordRequest) -> MessageResponse:
    return await auth_service.reset_password(payload)


@router.get("/me", response_model=MeProfileResponse)
async def me(
    session: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[UUID, Depends(require_user)],
) -> MeProfileResponse:
    profile = await session.get(Profile, user_id)
    if not profile:
        profile = await ensure_profile(session, str(user_id))
    return profile_to_me(profile)


@router.get("/me/dashboard", response_model=ProfileDashboardResponse)
async def me_dashboard(
    session: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[UUID, Depends(require_user)],
    domain: str = Query("owe", description="Domain slug for stats and lists"),
) -> ProfileDashboardResponse:
    return await get_profile_dashboard(session, user_id, domain)


@router.patch("/me/profile", response_model=MeProfileResponse)
async def me_profile_patch(
    payload: ProfileUpdateRequest,
    session: Annotated[AsyncSession, Depends(get_db)],
    user_id: Annotated[UUID, Depends(require_user)],
) -> MeProfileResponse:
    profile = await patch_me_profile(session, user_id, payload)
    return profile_to_me(profile)
