"""Shared version prefix for all V1 feature routers."""

from fastapi import APIRouter

from app.modules.onboarding.router import router as onboarding_router
from app.modules.places.router import router as places_router
from app.modules.saved_places.router import router as saved_places_router
from app.modules.users.router import router as users_router
from app.modules.voice.router import router as voice_router

router = APIRouter(prefix="/v1")

for feature_router in (users_router, onboarding_router, saved_places_router, places_router, voice_router):
    router.include_router(feature_router)
