"""Compose health and versioned API routes for application registration."""

from fastapi import APIRouter

from app.api.health import router as health_router
from app.api.v1.router import router as v1_router

router = APIRouter()
router.include_router(health_router)
router.include_router(v1_router)


def register_routes(app):
    app.include_router(router)
