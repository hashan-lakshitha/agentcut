"""Unified Video Agent Studio (v1.0.0) ASGI Server: FastAPI REST API + Static React UI + Mounted FastMCP (/mcp)."""

from __future__ import annotations

import os
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from app.api import router as studio_router
from app.db import init_db
from app.mcp_server import mcp


def _find_frontend_dist() -> Path | None:
    candidates = [
        Path("/app/frontend_dist"),
        Path(__file__).resolve().parent.parent / "frontend" / "dist",
    ]
    for p in candidates:
        if (p / "index.html").exists():
            return p
    return None


def create_app() -> FastAPI:
    """Create the unified ASGI application serving Studio UI (/), REST API (/api/*), and MCP (/mcp)."""
    mcp_starlette = mcp.streamable_http_app()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> Any:
        init_db()
        async with mcp.session_manager.run():
            yield

    app = FastAPI(
        title="Video Agent Studio",
        version="2.0.0",
        description="Unified Standalone AI Video Editing Studio + Antigravity MCP Server (36 tools)",
        lifespan=lifespan,
    )

    cors_env = os.environ.get(
        "STUDIO_CORS_ORIGINS",
        "http://127.0.0.1:8891,http://localhost:8891,http://127.0.0.1:5173,http://localhost:5173",
    ).strip()
    allowed_origins = [o.strip() for o in cors_env.split(",") if o.strip()]

    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def no_stale_cache_headers(request: Request, call_next: Any) -> Response:
        resp = await call_next(request)
        path = request.url.path
        if path.startswith("/api/") and not path.startswith("/api/media/"):
            resp.headers.setdefault("Cache-Control", "no-store, no-cache, must-revalidate, max-age=0")
            resp.headers.setdefault("Pragma", "no-cache")
        elif path.startswith("/assets/"):
            resp.headers.setdefault("Cache-Control", "public, max-age=31536000, immutable")
        return resp

    @app.get("/favicon.ico", include_in_schema=False)
    async def favicon() -> Response:
        return Response(status_code=204)

    @app.get("/health")
    async def health() -> JSONResponse:
        return JSONResponse(
            {
                "status": "ok",
                "service": "video-agent-studio",
                "version": "2.0.0",
                "ui": _find_frontend_dist() is not None,
                "mcp": True,
                "native_qc": True,
                "tools": 36,
            }
        )

    # Mount Studio REST API (/api/*)
    app.include_router(studio_router)

    # Preserve exact /mcp route from FastMCP with zero 307 redirect
    for route in mcp_starlette.routes:
        if getattr(route, "path", None) == "/mcp":
            app.router.routes.append(route)

    # Serve bundled React Studio SPA when built
    dist = _find_frontend_dist()
    if dist is not None:
        assets_dir = dist / "assets"
        if assets_dir.exists():
            app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="studio_assets")

        @app.get("/{full_path:path}")
        async def spa_fallback(full_path: str) -> FileResponse:
            if full_path.startswith(("api/", "mcp")):
                raise HTTPException(status_code=404, detail="Not found")
            candidate = (dist / full_path).resolve()
            if full_path and dist.resolve() in candidate.parents and candidate.is_file():
                return FileResponse(str(candidate))
            return FileResponse(
                str(dist / "index.html"),
                headers={
                    "Cache-Control": "no-store, no-cache, must-revalidate, max-age=0",
                    "Pragma": "no-cache",
                    "Expires": "0",
                },
            )

    return app


app = create_app()


def run_server() -> None:
    host = os.environ.get("VIDEO_AGENT_HOST", "0.0.0.0")
    port = int(os.environ.get("VIDEO_AGENT_PORT", "8891"))
    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    run_server()
