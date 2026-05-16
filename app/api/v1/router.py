from fastapi import APIRouter

from app.api.v1 import admin, auth, entries, health, media

router = APIRouter()
router.include_router(health.router)
router.include_router(auth.router)
router.include_router(admin.router)
router.include_router(entries.router)
router.include_router(media.router)
