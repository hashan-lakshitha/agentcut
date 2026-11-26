"""Shared route dependencies: HMAC cookie/bearer auth, path-traversal guard, slugs & project file listing."""

from __future__ import annotations

import hashlib
import hmac
import os
import re
from pathlib import Path
from typing import Any

from fastapi import Cookie, HTTPException, Request

from app.paths import path_info, to_container_path

COOKIE_NAME = "va_studio_session"


def studio_password() -> str:
    return os.environ.get("STUDIO_PASSWORD", "").strip()


def session_token(pw: str) -> str:
    return hmac.new(pw.encode("utf-8"), b"video-agent-studio-v1", hashlib.sha256).hexdigest()


def require_auth(
    request: Request,
    va_studio_session: str | None = Cookie(default=None),
) -> None:
    pw = studio_password()
    if not pw:
        return
    expected = session_token(pw)
    auth_hdr = request.headers.get("authorization", "")
    bearer = auth_hdr[7:].strip() if auth_hdr.lower().startswith("bearer ") else ""
    if hmac.compare_digest(va_studio_session or "", expected) or hmac.compare_digest(bearer, expected):
        return
    raise HTTPException(status_code=401, detail="Authentication required.")


def slug(name: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_-]+", "_", (name or "project").strip()).strip("_")
    return cleaned[:48] or "project"


def resolve_project_file(project: dict[str, Any], rel_or_abs: str | None) -> Path:
    """Resolve a project-relative or container path safely inside the project directory (blocks path traversal)."""
    proj_dir = Path(project["dir_path"]).resolve()
    if not rel_or_abs:
        if not project.get("source_path"):
            raise HTTPException(status_code=400, detail="Project has no source video yet.")
        target = Path(project["source_path"]).resolve()
    else:
        raw = rel_or_abs.strip().replace("\\", "/")
        cand = Path(raw)
        if cand.is_absolute() or re.match(r"^[A-Za-z]:/", raw):
            target = to_container_path(raw).resolve()
        else:
            target = (proj_dir / raw).resolve()
    if proj_dir not in target.parents and target != proj_dir:
        raise HTTPException(status_code=403, detail="Access outside project folder is not permitted.")
    if not target.exists():
        raise HTTPException(status_code=404, detail=f"File not found: {rel_or_abs}")
    return target


def list_project_files(proj_dir: Path, project_id: str) -> list[dict[str, Any]]:
    if not proj_dir.exists():
        return []
    items: list[dict[str, Any]] = []
    for p in sorted(proj_dir.rglob("*"), key=lambda x: x.stat().st_mtime if x.exists() else 0, reverse=True):
        if not p.is_file() or p.name.startswith("."):
            continue
        rel = p.relative_to(proj_dir).as_posix()
        ext = p.suffix.lower()
        kind = (
            "video"
            if ext in {".mp4", ".mov", ".mkv", ".webm"}
            else "audio"
            if ext in {".mp3", ".wav", ".aac", ".m4a"}
            else "image"
            if ext in {".png", ".jpg", ".jpeg", ".webp"}
            else "subtitle"
            if ext in {".ass", ".srt"}
            else "timeline"
            if ext in {".otio", ".json", ".md"}
            else "other"
        )
        items.append(
            {
                "name": p.name,
                "rel_path": rel,
                "kind": kind,
                "size_bytes": p.stat().st_size,
                "mtime": p.stat().st_mtime,
                "url": f"/api/media/{project_id}/{rel}",
                "download_url": f"/api/media/{project_id}/{rel}?download=1",
                **path_info(p),
            }
        )
    return items
