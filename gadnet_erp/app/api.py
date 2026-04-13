from __future__ import annotations

from fastapi import APIRouter

from .routers import devices, discovery, ui

api_router = APIRouter()

api_router.include_router(devices.router, prefix="/api", tags=["devices"])
api_router.include_router(discovery.router, prefix="/api", tags=["discovery"])
api_router.include_router(ui.router, tags=["ui"])

