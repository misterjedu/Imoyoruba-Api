from typing import Annotated
from uuid import UUID, uuid4

import httpx
from fastapi import APIRouter, Depends, HTTPException, status

from app.api.deps import require_user
from app.config import get_settings

router = APIRouter(prefix="/media", tags=["media"])
settings = get_settings()


@router.post("/upload-url")
async def create_upload_url(
    user_id: Annotated[UUID, Depends(require_user)],
    entry_slug: str,
    kind: str = "audio",
    mime_type: str = "audio/mpeg",
) -> dict[str, str]:
    """Return a storage path for client upload via Supabase Storage (signed URL when configured)."""
    if not settings.supabase_url or not settings.supabase_service_role_key:
        path = f"local-dev/{user_id}/{entry_slug}/{kind}-{uuid4()}"
        return {
            "storage_path": path,
            "upload_url": "",
            "message": "Configure SUPABASE_* for signed upload URLs",
        }

    path = f"{entry_slug}/{kind}/{uuid4()}"
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{settings.supabase_url.rstrip('/')}/storage/v1/object/upload/sign",
            headers={
                "apikey": settings.supabase_service_role_key,
                "Authorization": f"Bearer {settings.supabase_service_role_key}",
            },
            json={
                "bucketName": settings.supabase_storage_bucket,
                "objectName": path,
                "expiresIn": 3600,
            },
        )
    if resp.status_code >= 400:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, detail="Storage signing failed")
    data = resp.json()
    return {
        "storage_path": path,
        "upload_url": data.get("signedURL") or data.get("signedUrl", ""),
    }
