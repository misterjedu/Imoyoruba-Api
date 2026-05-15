import uuid
from functools import lru_cache
from typing import Any, Optional

import httpx
import jwt
from fastapi import HTTPException, status
from jwt import PyJWKClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import get_settings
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

settings = get_settings()


class SupabaseAuthService:
    def __init__(self) -> None:
        self.base = settings.supabase_url.rstrip("/")
        self.anon_key = settings.supabase_anon_key
        self.service_key = settings.supabase_service_role_key

    def _headers(self, use_service: bool = False) -> dict[str, str]:
        key = self.service_key if use_service else self.anon_key
        return {
            "apikey": key,
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        }

    def _auth_error_detail(self, resp: httpx.Response) -> str:
        try:
            data = resp.json()
            if isinstance(data, dict):
                return str(
                    data.get("msg")
                    or data.get("error_description")
                    or data.get("message")
                    or data
                )
        except Exception:
            pass
        return resp.text or "Authentication failed"

    async def register(self, payload: RegisterRequest) -> RegisterResponse:
        if not self.base or not self.anon_key:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase is not configured",
            )
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.base}/auth/v1/signup",
                headers=self._headers(),
                json={
                    "email": str(payload.email),
                    "password": payload.password,
                    "data": {"display_name": payload.display_name},
                },
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail=self._auth_error_detail(resp),
            )
        data = resp.json()
        session = data.get("session") or {}
        user = data.get("user") or {}
        user_id = user.get("id")
        if not user_id:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail="Sign-up did not return a user id",
            )
        if not session.get("access_token"):
            return RegisterResponse(
                user_id=user_id,
                confirmation_required=True,
            )
        return RegisterResponse(
            user_id=user_id,
            confirmation_required=False,
            access_token=session["access_token"],
            refresh_token=session["refresh_token"],
            expires_in=session.get("expires_in", 3600),
        )

    async def login(self, payload: LoginRequest) -> AuthResponse:
        if not self.base or not self.anon_key:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail="Supabase is not configured")
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.base}/auth/v1/token?grant_type=password",
                headers=self._headers(),
                json={"email": str(payload.email), "password": payload.password},
            )
        if resp.status_code >= 400:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid credentials")
        data = resp.json()
        return AuthResponse(
            access_token=data["access_token"],
            refresh_token=data["refresh_token"],
            expires_in=data.get("expires_in", 3600),
            user_id=data["user"]["id"],
        )

    async def refresh(self, payload: RefreshRequest) -> AuthResponse:
        if not self.base or not self.anon_key:
            raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail="Supabase is not configured")
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{self.base}/auth/v1/token?grant_type=refresh_token",
                headers=self._headers(),
                json={"refresh_token": payload.refresh_token},
            )
        if resp.status_code >= 400:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Invalid refresh token")
        data = resp.json()
        return AuthResponse(
            access_token=data["access_token"],
            refresh_token=data["refresh_token"],
            expires_in=data.get("expires_in", 3600),
            user_id=data["user"]["id"],
        )

    async def forgot_password(self, payload: ForgotPasswordRequest) -> MessageResponse:
        if not self.base or not self.anon_key:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase is not configured",
            )
        async with httpx.AsyncClient() as client:
            await client.post(
                f"{self.base}/auth/v1/recover",
                headers=self._headers(),
                json={
                    "email": str(payload.email),
                    "options": {"redirect_to": payload.redirect_to},
                },
            )
        return MessageResponse(
            message="If an account exists for this email, a password reset link has been sent.",
        )

    async def reset_password(self, payload: ResetPasswordRequest) -> MessageResponse:
        if not self.base or not self.anon_key:
            raise HTTPException(
                status.HTTP_503_SERVICE_UNAVAILABLE,
                detail="Supabase is not configured",
            )
        headers = {
            "apikey": self.anon_key,
            "Authorization": f"Bearer {payload.access_token}",
            "Content-Type": "application/json",
        }
        async with httpx.AsyncClient() as client:
            resp = await client.put(
                f"{self.base}/auth/v1/user",
                headers=headers,
                json={"password": payload.password},
            )
        if resp.status_code >= 400:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail=self._auth_error_detail(resp),
            )
        return MessageResponse(message="Password updated successfully.")


async def ensure_profile(session: AsyncSession, user_id: str, display_name: Optional[str] = None) -> Profile:
    uid = uuid.UUID(user_id)
    meta_name = (
        display_name.strip()
        if display_name is not None and display_name.strip()
        else None
    )
    profile = await session.get(Profile, uid)
    if profile:
        if meta_name and not (profile.display_name or "").strip():
            profile.display_name = meta_name
            await session.flush()
        return profile
    profile = Profile(id=uid, display_name=meta_name, role="contributor")
    session.add(profile)
    await session.flush()
    return profile


@lru_cache
def _jwks_client() -> PyJWKClient | None:
    if not settings.supabase_url:
        return None
    url = f"{settings.supabase_url.rstrip('/')}/auth/v1/.well-known/jwks.json"
    return PyJWKClient(url, cache_keys=True)


def decode_access_token(token: str) -> dict[str, Any]:
    """
    Verify Supabase access tokens.

    Supports:
    - **JWT Signing Keys** (current): asymmetric keys via JWKS (no secret in .env)
    - **Legacy JWT Secret**: HS256 with SUPABASE_JWT_SECRET
    """
    if settings.auth_skip_verify:
        return jwt.decode(token, options={"verify_signature": False})

    decode_kwargs: dict[str, Any] = {"audience": "authenticated"}
    last_error: Exception | None = None

    client = _jwks_client()
    if client is not None:
        try:
            signing_key = client.get_signing_key_from_jwt(token)
            return jwt.decode(
                token,
                signing_key.key,
                algorithms=["RS256", "ES256", "EdDSA"],
                **decode_kwargs,
            )
        except Exception as exc:
            last_error = exc

    if settings.supabase_jwt_secret:
        try:
            return jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                **decode_kwargs,
            )
        except Exception as exc:
            last_error = exc

    if not settings.supabase_url and not settings.supabase_jwt_secret:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Configure SUPABASE_URL (JWKS) or SUPABASE_JWT_SECRET (legacy)",
        )

    raise HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        detail=f"Invalid token: {last_error}" if last_error else "Invalid token",
    )
