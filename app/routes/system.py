"""System, Auth, Settings, Fonts, Templates, LUTs & YouTube Heatmap routes."""

from __future__ import annotations

import hmac
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Cookie, Depends, File, HTTPException, Request, Response, UploadFile
from pydantic import BaseModel

from app.db import get_all_settings, update_settings
from app.paths import path_info
from app.routes.deps import COOKIE_NAME, require_auth, session_token, slug, studio_password
from app.tools.captions import list_fonts
from app.tools.highlights import fetch_youtube_heatmap
from app.tools.luts import get_luts_dir, list_luts
from app.tools.quality import run_doctor
from app.tools.templates import list_motion_templates

router = APIRouter()


class LoginBody(BaseModel):
    password: str


@router.get("/auth/status")
def api_auth_status(request: Request, va_studio_session: str | None = Cookie(default=None)) -> dict[str, Any]:
    pw = studio_password()
    if not pw:
        return {"auth_enabled": False, "authenticated": True}
    expected = session_token(pw)
    auth_hdr = request.headers.get("authorization", "")
    bearer = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else ""
    ok = hmac.compare_digest(va_studio_session or "", expected) or hmac.compare_digest(bearer, expected)
    return {"auth_enabled": True, "authenticated": ok}


@router.post("/auth/login")
def api_login(body: LoginBody, response: Response) -> dict[str, Any]:
    pw = studio_password()
    if not pw:
        return {"ok": True, "auth_enabled": False}
    if not hmac.compare_digest(body.password.strip(), pw):
        raise HTTPException(status_code=401, detail="Invalid password.")
    tok = session_token(pw)
    response.set_cookie(COOKIE_NAME, tok, httponly=True, samesite="lax", max_age=60 * 60 * 24 * 7)
    return {"ok": True, "auth_enabled": True}


@router.post("/auth/logout")
def api_logout(response: Response) -> dict[str, Any]:
    response.delete_cookie(COOKIE_NAME)
    return {"ok": True}


@router.get("/doctor", dependencies=[Depends(require_auth)])
def api_doctor() -> dict[str, Any]:
    return run_doctor()


@router.get("/fonts", dependencies=[Depends(require_auth)])
def api_fonts() -> dict[str, Any]:
    return list_fonts()


@router.get("/settings", dependencies=[Depends(require_auth)])
def api_get_settings() -> dict[str, Any]:
    return {"ok": True, "settings": get_all_settings(mask_secrets=True)}


@router.put("/settings", dependencies=[Depends(require_auth)])
def api_put_settings(payload: dict[str, Any]) -> dict[str, Any]:
    return {"ok": True, "settings": update_settings(payload)}


@router.get("/templates", dependencies=[Depends(require_auth)])
def api_list_templates() -> dict[str, Any]:
    return list_motion_templates()


@router.get("/luts", dependencies=[Depends(require_auth)])
def api_list_luts() -> dict[str, Any]:
    return list_luts()


@router.post("/luts/upload", dependencies=[Depends(require_auth)])
async def api_upload_lut(file: UploadFile = File(...)) -> dict[str, Any]:
    fname = Path(file.filename or "custom.cube").name
    if not fname.lower().endswith(".cube"):
        raise HTTPException(status_code=400, detail="Only .cube 3D LUT files are supported.")
    dest = get_luts_dir() / (slug(Path(fname).stem) + ".cube")
    dest.write_bytes(await file.read())
    return {"ok": True, "lut": path_info(dest), "luts": list_luts()["luts"]}


class HeatmapBody(BaseModel):
    url: str


@router.post("/youtube-heatmap", dependencies=[Depends(require_auth)])
def api_youtube_heatmap(body: HeatmapBody) -> dict[str, Any]:
    return fetch_youtube_heatmap(body.url.strip())
