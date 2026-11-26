"""Project lifecycle, HTTP Range media streaming, probe/inspect, manifest, BrandKit, frame notes & immutable versions."""

from __future__ import annotations

import asyncio
import json
import mimetypes
import re
import shutil
import uuid
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from app.db import (
    create_project,
    delete_project,
    get_caption_draft,
    get_project,
    get_video_root,
    list_projects,
    update_project,
)
from app.paths import path_info
from app.routes.deps import list_project_files, require_auth, resolve_project_file, slug
from app.tools.ingest import probe_video
from app.tools.jobs import get_job_status, start_background_job
from app.tools.textcut import build_transcript_document
from app.tools.workspace import (
    add_frame_note,
    get_brandkit,
    list_frame_notes,
    load_manifest,
    load_tweaks,
    manage_project_versions,
    resolve_frame_note,
    save_brandkit,
    save_manifest,
)

router = APIRouter()


@router.get("/projects", dependencies=[Depends(require_auth)])
def api_list_projects() -> dict[str, Any]:
    projects = list_projects()
    known_dirs = {Path(p["dir_path"]).resolve() for p in projects}
    vroot = get_video_root()
    discoverable: list[dict[str, Any]] = []
    if vroot.exists():
        for child in sorted(vroot.iterdir()):
            if not child.is_dir() or child.name.startswith("_") or child.resolve() in known_dirs:
                continue
            src = child / "source.mp4"
            if not src.exists():
                mp4s = sorted(child.glob("*.mp4"))
                src = mp4s[0] if mp4s else None
            if src and src.exists():
                discoverable.append({"folder": child.name, "source_file": src.name, **path_info(child)})
    return {"ok": True, "projects": projects, "discoverable_folders": discoverable[:25]}


class ImportFolderBody(BaseModel):
    folder: str


@router.post("/projects/import-folder", dependencies=[Depends(require_auth)])
def api_import_folder(body: ImportFolderBody) -> dict[str, Any]:
    vroot = get_video_root().resolve()
    target_dir = (vroot / body.folder).resolve()
    if vroot not in target_dir.parents or not target_dir.is_dir():
        raise HTTPException(status_code=404, detail="Folder not found in video workspace.")
    src = target_dir / "source.mp4"
    if not src.exists():
        mp4s = sorted(target_dir.glob("*.mp4"))
        if not mp4s:
            raise HTTPException(status_code=400, detail="No MP4 file found in folder.")
        src = mp4s[0]
    meta = probe_video(str(src), detect_silences=False, detect_cuts=False)
    proj = create_project(name=body.folder, dir_path=target_dir, source_path=src, probe=meta, status="ready")
    return {"ok": True, "project": proj}


@router.post("/projects/upload", dependencies=[Depends(require_auth)])
async def api_upload_project(file: UploadFile = File(...), name: str = Form(default="")) -> dict[str, Any]:
    orig_name = file.filename or "source.mp4"
    proj_name = name.strip() or Path(orig_name).stem
    pid = uuid.uuid4().hex[:10]
    proj_dir = get_video_root() / f"{slug(proj_name)}_{pid[:6]}"
    proj_dir.mkdir(parents=True, exist_ok=True)
    ext = Path(orig_name).suffix.lower() if Path(orig_name).suffix else ".mp4"
    dest = proj_dir / f"source{ext}"

    with dest.open("wb") as out:
        while True:
            chunk = await file.read(1024 * 1024)
            if not chunk:
                break
            out.write(chunk)

    meta = await asyncio.to_thread(probe_video, str(dest), False, False)
    proj = create_project(name=proj_name, dir_path=proj_dir, source_path=dest, probe=meta, status="ready", project_id=pid)
    return {"ok": True, "project": proj}


class DownloadProjectBody(BaseModel):
    url: str
    name: str = ""


@router.post("/projects/download", dependencies=[Depends(require_auth)])
def api_download_project(body: DownloadProjectBody) -> dict[str, Any]:
    url = body.url.strip()
    if not url.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="Valid http(s) video URL required.")
    pid = uuid.uuid4().hex[:10]
    proj_name = body.name.strip() or f"video_{pid[:6]}"
    proj_dir = get_video_root() / f"{slug(proj_name)}_{pid[:6]}"
    proj_dir.mkdir(parents=True, exist_ok=True)
    proj = create_project(
        name=proj_name,
        dir_path=proj_dir,
        source_path=proj_dir / "source.mp4",
        source_url=url,
        status="downloading",
        project_id=pid,
    )

    def _on_done(res: dict[str, Any]) -> None:
        p = Path(res["container_path"])
        update_project(pid, source_path=p, probe=res.get("probe"), status="ready")

    job = start_background_job(
        "video_download",
        {"url": url, "out_dir": str(proj_dir), "filename": "source.mp4"},
        project_id=pid,
        on_complete=_on_done,
    )
    return {"ok": True, "project": proj, "job": job}


class CreateMotionProjectBody(BaseModel):
    name: str = "Motion_Scene"
    aspect: str = "9:16"
    duration_s: float = 10.0
    fps: float = 30.0
    bg_color: str = "#0A0E17"
    template_id: str | None = None


@router.post("/projects/create-motion", dependencies=[Depends(require_auth)])
def api_create_motion_project(body: CreateMotionProjectBody) -> dict[str, Any]:
    """Create a blank Full-Canvas Motion Graphics / Faceless Explainer project (no source video required)."""
    aspect_dims = {
        "9:16": (1080, 1920),
        "16:9": (1920, 1080),
        "1:1": (1080, 1080),
        "4:5": (1080, 1350),
    }
    w, h = aspect_dims.get(body.aspect.strip(), (1080, 1920))
    dur = max(1.0, min(600.0, float(body.duration_s or 10.0)))
    fps_val = max(15.0, min(60.0, float(body.fps or 30.0)))
    pid = uuid.uuid4().hex[:10]
    proj_name = body.name.strip() or f"motion_{pid[:6]}"
    proj_dir = get_video_root() / f"{slug(proj_name)}_{pid[:6]}"
    proj_dir.mkdir(parents=True, exist_ok=True)

    synthetic_probe = {
        "duration_s": dur,
        "video": {"width": w, "height": h, "fps": fps_val, "fps_raw": f"{int(round(fps_val))}/1"},
        "audio": None,
        "mode": "motion_scene",
    }
    proj = create_project(
        name=proj_name,
        dir_path=proj_dir,
        source_path=None,
        probe=synthetic_probe,
        status="ready",
        project_id=pid,
    )
    save_manifest(proj_dir, {"mode": "motion_scene", "bg_color": body.bg_color or "#0A0E17", "overlays": []})

    if body.template_id:
        from app.tools.templates import apply_motion_template

        apply_motion_template(proj_dir, body.template_id, start_s=0.0, duration_s=min(dur, 6.0))

    return {"ok": True, "project": proj}


@router.get("/projects/{project_id}", dependencies=[Depends(require_auth)])
def api_get_project(project_id: str) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    proj_dir = Path(proj["dir_path"])
    files = list_project_files(proj_dir, project_id)
    draft = get_caption_draft(project_id)
    jobs = get_job_status(project_id=project_id)["jobs"]

    hl_path = proj_dir / "highlights_candidates.json"
    highlights = None
    if hl_path.exists():
        try:
            highlights = json.loads(hl_path.read_text(encoding="utf-8"))
        except Exception:
            pass

    transcript = None
    tdir = proj_dir / "transcripts"
    if tdir.exists():
        tfiles = sorted(tdir.glob("*.json"), key=lambda x: x.stat().st_mtime, reverse=True)
        if tfiles:
            try:
                transcript = json.loads(tfiles[0].read_text(encoding="utf-8"))
            except Exception:
                pass

    manifest = load_manifest(proj_dir)
    brandkit = get_brandkit(proj_dir)
    tweaks = load_tweaks(proj_dir)
    notes_info = list_frame_notes(proj_dir, status="all")
    versions_info = manage_project_versions(proj_dir, action="list")
    transcript_doc = (
        build_transcript_document(transcript, deleted_word_ids=(manifest.get("textcut") or {}).get("deleted_word_ids"))
        if transcript
        else None
    )

    return {
        "ok": True,
        "project": proj,
        "files": files,
        "caption_draft": draft,
        "highlights": highlights,
        "transcript": transcript,
        "transcript_doc": transcript_doc,
        "manifest": manifest,
        "brandkit": brandkit,
        "tweaks": tweaks,
        "notes": notes_info["notes"],
        "versions": versions_info["versions"],
        "jobs": jobs,
    }


@router.delete("/projects/{project_id}", dependencies=[Depends(require_auth)])
def api_delete_project(project_id: str, delete_files: bool = False) -> dict[str, Any]:
    proj = delete_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    if delete_files:
        pdir = Path(proj["dir_path"]).resolve()
        vroot = get_video_root().resolve()
        if vroot in pdir.parents and pdir.exists():
            shutil.rmtree(pdir, ignore_errors=True)
    return {"ok": True, "deleted": project_id}


@router.get("/media/{project_id}/{rel_path:path}", dependencies=[Depends(require_auth)])
def api_serve_media(project_id: str, rel_path: str, request: Request, download: int = 0) -> Response:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    file_path = resolve_project_file(proj, rel_path)
    mime, _ = mimetypes.guess_type(str(file_path))
    media_type = mime or "application/octet-stream"
    if download:
        return FileResponse(str(file_path), media_type=media_type, filename=file_path.name)

    file_size = file_path.stat().st_size
    range_header = request.headers.get("range")
    if not range_header:
        return FileResponse(str(file_path), media_type=media_type, headers={"Accept-Ranges": "bytes"})

    m = re.match(r"bytes=(\d*)-(\d*)", range_header)
    if not m:
        return FileResponse(str(file_path), media_type=media_type, headers={"Accept-Ranges": "bytes"})

    start = int(m.group(1)) if m.group(1) else 0
    end = min(file_size - 1, int(m.group(2)) if m.group(2) else start + 2 * 1024 * 1024 - 1)
    if start >= file_size:
        raise HTTPException(status_code=416, detail="Range not satisfiable.")
    chunk_len = end - start + 1

    def _iter_file() -> Any:
        with file_path.open("rb") as fh:
            fh.seek(start)
            remaining = chunk_len
            while remaining > 0:
                buf = fh.read(min(65536, remaining))
                if not buf:
                    break
                remaining -= len(buf)
                yield buf

    return StreamingResponse(
        _iter_file(),
        status_code=206,
        media_type=media_type,
        headers={
            "Content-Range": f"bytes {start}-{end}/{file_size}",
            "Accept-Ranges": "bytes",
            "Content-Length": str(chunk_len),
        },
    )


class SourceFileBody(BaseModel):
    target_file: str | None = None


@router.post("/projects/{project_id}/probe", dependencies=[Depends(require_auth)])
def api_probe_project(project_id: str, body: SourceFileBody = SourceFileBody()) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    src = resolve_project_file(proj, body.target_file)
    res = probe_video(str(src), detect_silences=True, detect_cuts=True)
    if not body.target_file:
        update_project(project_id, probe=res)
    return {"ok": True, "probe": res}


class InspectBody(BaseModel):
    target_file: str | None = None
    contact_sheet: bool = True
    extract_audio_chunks: bool = True
    chunk_seconds: int = 20


@router.post("/projects/{project_id}/inspect", dependencies=[Depends(require_auth)])
def api_inspect_project(project_id: str, body: InspectBody) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    src = resolve_project_file(proj, body.target_file)
    job = start_background_job(
        "video_extract_inspect",
        {
            "video_path": str(src),
            "out_dir": str(Path(proj["dir_path"]) / "inspect"),
            "contact_sheet": body.contact_sheet,
            "extract_audio_chunks": body.extract_audio_chunks,
            "chunk_seconds": body.chunk_seconds,
        },
        project_id=project_id,
    )
    return {"ok": True, "job": job}


@router.put("/projects/{project_id}/manifest", dependencies=[Depends(require_auth)])
def api_update_manifest(project_id: str, patch: dict[str, Any]) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    return {"ok": True, "manifest": save_manifest(proj["dir_path"], patch)}


@router.get("/projects/{project_id}/brandkit", dependencies=[Depends(require_auth)])
def api_get_brandkit(project_id: str) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    return {"ok": True, "brandkit": get_brandkit(proj["dir_path"])}


@router.put("/projects/{project_id}/brandkit", dependencies=[Depends(require_auth)])
def api_put_brandkit(project_id: str, updates: dict[str, Any]) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    return {"ok": True, "brandkit": save_brandkit(proj["dir_path"], updates)}


class FrameNoteCreateBody(BaseModel):
    timestamp_s: float
    note: str
    bbox: list[float] | None = None
    target_file: str | None = None
    end_timestamp_s: float | None = None


@router.get("/projects/{project_id}/notes", dependencies=[Depends(require_auth)])
def api_list_notes(project_id: str, status: str = "all") -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    return list_frame_notes(proj["dir_path"], status=status)


@router.post("/projects/{project_id}/notes", dependencies=[Depends(require_auth)])
def api_add_note(project_id: str, body: FrameNoteCreateBody) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    vid = str(resolve_project_file(proj, body.target_file)) if body.target_file else proj.get("source_path")
    try:
        return add_frame_note(
            proj["dir_path"],
            timestamp_s=body.timestamp_s,
            note=body.note,
            bbox=body.bbox,
            video_path=vid,
            author="user",
            end_timestamp_s=body.end_timestamp_s,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class FrameNoteResolveBody(BaseModel):
    resolution: str = ""
    status: str = "resolved"


@router.patch("/projects/{project_id}/notes/{note_id}", dependencies=[Depends(require_auth)])
def api_resolve_note(project_id: str, note_id: str, body: FrameNoteResolveBody) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    try:
        return resolve_frame_note(proj["dir_path"], note_id, resolution=body.resolution, status=body.status)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


class VersionActionBody(BaseModel):
    action: str = "snapshot"
    label: str = ""
    version_id: str | None = None


@router.get("/projects/{project_id}/versions", dependencies=[Depends(require_auth)])
def api_list_versions(project_id: str) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    return manage_project_versions(proj["dir_path"], action="list")


@router.post("/projects/{project_id}/versions", dependencies=[Depends(require_auth)])
def api_version_action(project_id: str, body: VersionActionBody) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    try:
        extra = {"caption_draft": get_caption_draft(project_id)} if body.action == "snapshot" else None
        return manage_project_versions(
            proj["dir_path"],
            action=body.action,
            label=body.label,
            version_id=body.version_id,
            extra_state=extra,
        )
    except (ValueError, FileNotFoundError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
