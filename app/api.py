"""Modular Studio REST API router aggregator (replaces legacy 1,382-line monolith)."""

from __future__ import annotations

from fastapi import APIRouter

from app.routes.captions import router as captions_router
from app.routes.media_ai import router as media_ai_router
from app.routes.overlays import router as overlays_router
from app.routes.projects import router as projects_router
from app.routes.render_jobs import router as render_jobs_router
from app.routes.system import router as system_router

router = APIRouter(prefix="/api", tags=["studio"])
router.include_router(system_router)
router.include_router(projects_router)
router.include_router(media_ai_router)
router.include_router(captions_router)
router.include_router(overlays_router)
router.include_router(render_jobs_router)
