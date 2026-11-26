"""Unified Master Export, Broadcast Render, Native QC, DaVinci OTIO & Background Jobs (SSE + Cancel)."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.db import get_project
from app.routes.deps import require_auth, resolve_project_file, slug
from app.tools.jobs import cancel_background_job, get_job_status, start_background_job
from app.tools.nle_export import export_otio_timeline
from app.tools.quality import check_video_quality
from app.tools.workspace import list_frame_notes, load_manifest

router = APIRouter()


class RenderBroadcastBody(BaseModel):
    target_file: str | None = None
    ass_file: str | None = None
    output_name: str = "master_broadcast.mp4"
    trim_start: float = 0.0
    trim_end: float | None = None
    color_preset: str = "broadcast_lift"
    lut_name: str | None = None
    color_adjust: dict[str, Any] | None = None
    add_bottom_scrim: bool = True
    scrim_spare_right_pip: bool = False
    progress_bar_color: str | None = "#F5B041"
    normalize_lufs: float = -14.0
    presence_eq: bool = True
    crf: int = 18
    encoder: str = "auto"


@router.post("/projects/{project_id}/render/broadcast", dependencies=[Depends(require_auth)])
def api_render_broadcast(project_id: str, body: RenderBroadcastBody) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    src = resolve_project_file(proj, body.target_file)
    ass_p = str(resolve_project_file(proj, body.ass_file)) if body.ass_file else None
    out_file = Path(proj["dir_path"]) / "final" / (slug(Path(body.output_name).stem) + ".mp4")
    verify_dir = Path(proj["dir_path"]) / "final" / "verify"

    job = start_background_job(
        "video_render_broadcast",
        {
            "source_path": str(src),
            "out_path": str(out_file),
            "trim_start": body.trim_start,
            "trim_end": body.trim_end,
            "ass_path": ass_p,
            "fonts_dir": "/app/fonts" if ass_p else None,
            "color_preset": body.color_preset,
            "lut_path": body.lut_name or None,
            "color_adjust": body.color_adjust,
            "add_bottom_scrim": body.add_bottom_scrim,
            "scrim_spare_right_pip": body.scrim_spare_right_pip,
            "progress_bar_color": body.progress_bar_color or None,
            "normalize_lufs": body.normalize_lufs,
            "presence_eq": body.presence_eq,
            "crf": body.crf,
            "verify_timestamps": [1.5, 5.0] if (body.trim_end is None or body.trim_end > 6.0) else [0.5],
            "verify_dir": str(verify_dir),
            "encoder": body.encoder,
        },
        project_id=project_id,
    )
    return {"ok": True, "job": job}


class RenderMasterBody(BaseModel):
    target_file: str | None = None
    ass_file: str | None = None
    output_name: str = "master_export.mp4"
    include_overlays: bool = True
    color_preset: str | None = None
    lut_name: str | None = None
    color_adjust: dict[str, Any] | None = None
    add_bottom_scrim: bool = True
    scrim_spare_right_pip: bool = False
    progress_bar_color: str | None = "#F5B041"
    normalize_lufs: float = -14.0
    presence_eq: bool = True
    crf: int = 18
    encoder: str = "auto"
    run_qc: bool = True


@router.post("/projects/{project_id}/render/master", dependencies=[Depends(require_auth)])
def api_render_master(project_id: str, body: RenderMasterBody) -> dict[str, Any]:
    """Unified 1-click Master Export compositing ALL enabled HTML overlays + .cube LUT + grade + scrim + ASS last + -14 LUFS."""
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    src = resolve_project_file(proj, body.target_file)
    ass_p = str(resolve_project_file(proj, body.ass_file)) if body.ass_file else None
    out_file = Path(proj["dir_path"]) / "final" / (slug(Path(body.output_name).stem) + ".mp4")

    job = start_background_job(
        "video_render_master",
        {
            "project_dir": proj["dir_path"],
            "source_path": str(src),
            "out_path": str(out_file),
            "include_overlays": body.include_overlays,
            "ass_path": ass_p,
            "fonts_dir": "/app/fonts" if ass_p else None,
            "color_preset": body.color_preset,
            "lut_path": body.lut_name,
            "color_adjust": body.color_adjust,
            "add_bottom_scrim": body.add_bottom_scrim,
            "scrim_spare_right_pip": body.scrim_spare_right_pip,
            "progress_bar_color": body.progress_bar_color or None,
            "normalize_lufs": body.normalize_lufs,
            "presence_eq": body.presence_eq,
            "crf": body.crf,
            "encoder": body.encoder,
            "run_qc": body.run_qc,
        },
        project_id=project_id,
    )
    return {"ok": True, "job": job}


class QualityCheckBody(BaseModel):
    target_file: str | None = None


@router.post("/projects/{project_id}/quality-check", dependencies=[Depends(require_auth)])
def api_quality_check(project_id: str, body: QualityCheckBody = QualityCheckBody()) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    src = resolve_project_file(proj, body.target_file)
    return {"ok": True, "qc": check_video_quality(str(src))}


class ExportOtioBody(BaseModel):
    cutlist_file: str | None = None
    timeline_name: str = "VideoAgentStudio_Edit"


@router.post("/projects/{project_id}/export-otio", dependencies=[Depends(require_auth)])
def api_export_otio(project_id: str, body: ExportOtioBody = ExportOtioBody()) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    proj_dir = Path(proj["dir_path"])
    if body.cutlist_file:
        cut_src: dict[str, Any] | str = str(resolve_project_file(proj, body.cutlist_file))
    elif (proj_dir / "autocut" / "auto_cuts.json").exists():
        cut_src = str(proj_dir / "autocut" / "auto_cuts.json")
    else:
        src = resolve_project_file(proj, None)
        dur = float(proj.get("duration_s") or 10.0)
        cut_src = {
            "fps": proj.get("fps") or 30.0,
            "segments": [{"source": str(src), "start": 0.0, "end": dur, "mode": "normal"}],
        }
    out_otio = proj_dir / "final" / f"{slug(body.timeline_name)}.otio"
    notes_list = list_frame_notes(proj_dir, status="all")["notes"]
    overlays_list = load_manifest(proj_dir).get("overlays") or []
    res = export_otio_timeline(
        cutlist=cut_src,
        out_otio=str(out_otio),
        timeline_name=body.timeline_name,
        notes=notes_list,
        overlays=overlays_list,
    )
    rel = out_otio.relative_to(proj_dir).as_posix()
    return {"ok": True, "result": res, "download_url": f"/api/media/{project_id}/{rel}?download=1"}


@router.get("/jobs", dependencies=[Depends(require_auth)])
def api_list_jobs(project_id: str | None = None) -> dict[str, Any]:
    return get_job_status(project_id=project_id)


@router.get("/jobs/{job_id}", dependencies=[Depends(require_auth)])
def api_get_job(job_id: str) -> dict[str, Any]:
    try:
        return get_job_status(job_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/jobs/{job_id}/cancel", dependencies=[Depends(require_auth)])
def api_cancel_job(job_id: str) -> dict[str, Any]:
    try:
        return cancel_background_job(job_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/jobs/{job_id}/stream", dependencies=[Depends(require_auth)])
async def api_stream_job(job_id: str) -> StreamingResponse:
    async def _gen() -> Any:
        while True:
            try:
                st = get_job_status(job_id)
            except KeyError:
                yield f"data: {json.dumps({'error': 'not_found'})}\n\n"
                break
            yield f"data: {json.dumps(st, ensure_ascii=False, default=str)}\n\n"
            if st.get("status") in {"completed", "failed", "cancelled"}:
                break
            await asyncio.sleep(0.8)

    return StreamingResponse(_gen(), media_type="text/event-stream")
