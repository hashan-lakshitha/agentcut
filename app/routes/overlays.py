"""Deterministic HTML frame(t) motion overlays & zero-token tweaks.json routes."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from app.db import get_project
from app.routes.deps import require_auth, resolve_project_file, slug
from app.tools.jobs import start_background_job
from app.tools.motion_overlay import inject_runtime_into_html, render_html_overlay_proof
from app.tools.templates import apply_motion_template
from app.tools.workspace import get_brandkit, load_manifest, load_tweaks, save_manifest, save_tweaks

router = APIRouter()


@router.put("/projects/{project_id}/tweaks/{overlay_id}", dependencies=[Depends(require_auth)])
def api_put_tweaks(project_id: str, overlay_id: str, element_tweaks: dict[str, Any]) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    return {"ok": True, "tweaks": save_tweaks(proj["dir_path"], overlay_id, element_tweaks)}


class ApplyTemplateBody(BaseModel):
    template_id: str
    params: dict[str, Any] = Field(default_factory=dict)
    start_s: float = 0.0
    duration_s: float | None = None
    label: str | None = None
    overlay_id: str | None = None


@router.post("/projects/{project_id}/overlays/apply", dependencies=[Depends(require_auth)])
def api_apply_overlay(project_id: str, body: ApplyTemplateBody) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    try:
        return apply_motion_template(
            proj["dir_path"],
            template_id=body.template_id,
            params=body.params,
            start_s=body.start_s,
            duration_s=body.duration_s,
            label=body.label,
            overlay_id=body.overlay_id,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/projects/{project_id}/overlays/{overlay_id}", dependencies=[Depends(require_auth)])
def api_delete_overlay(project_id: str, overlay_id: str) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    manifest = load_manifest(proj["dir_path"])
    overlays = [o for o in (manifest.get("overlays") or []) if o.get("id") != overlay_id]
    save_manifest(proj["dir_path"], {"overlays": overlays})
    return {"ok": True, "overlays": overlays}


@router.get("/projects/{project_id}/overlays/{overlay_id}/preview", dependencies=[Depends(require_auth)])
def api_preview_overlay(project_id: str, overlay_id: str) -> HTMLResponse:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    manifest = load_manifest(proj["dir_path"])
    ov = next((o for o in (manifest.get("overlays") or []) if o.get("id") == overlay_id), None)
    if not ov:
        raise HTTPException(status_code=404, detail="Overlay not found.")
    html_file = resolve_project_file(proj, ov["html_rel"])
    tw = (load_tweaks(proj["dir_path"]).get("overlays") or {}).get(overlay_id) or {}
    bk = get_brandkit(proj["dir_path"])
    injected = inject_runtime_into_html(html_file.read_text(encoding="utf-8"), tweaks=tw, brandkit=bk)
    return HTMLResponse(content=injected)


class OverlayRenderBody(BaseModel):
    target_file: str | None = None
    t: float = 1.2
    output_name: str = ""
    encoder: str = "auto"
    full_canvas_mp4: bool = False
    bg_color: str | None = None
    audio_file: str | None = None


@router.post("/projects/{project_id}/overlays/{overlay_id}/proof", dependencies=[Depends(require_auth)])
def api_proof_overlay(project_id: str, overlay_id: str, body: OverlayRenderBody = OverlayRenderBody()) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    pdir = Path(proj["dir_path"])
    manifest = load_manifest(pdir)
    ov = next((o for o in (manifest.get("overlays") or []) if o.get("id") == overlay_id), None)
    if not ov:
        raise HTTPException(status_code=404, detail="Overlay not found.")
    html_file = resolve_project_file(proj, ov["html_rel"])
    tw = (load_tweaks(pdir).get("overlays") or {}).get(overlay_id) or {}
    bk = get_brandkit(pdir)
    proof_out = pdir / "overlays" / "verify" / f"{overlay_id}_proof.png"
    try:
        res = render_html_overlay_proof(
            str(html_file),
            str(proof_out),
            t=body.t,
            width=int(proj.get("width") or 1920),
            height=int(proj.get("height") or 1080),
            tweaks=tw,
            brandkit=bk,
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    rel = proof_out.relative_to(pdir).as_posix()
    return {"ok": True, "result": res, "proof_url": f"/api/media/{project_id}/{rel}"}


@router.post("/projects/{project_id}/overlays/{overlay_id}/render", dependencies=[Depends(require_auth)])
def api_render_overlay(project_id: str, overlay_id: str, body: OverlayRenderBody = OverlayRenderBody()) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    pdir = Path(proj["dir_path"])
    manifest = load_manifest(pdir)
    ov = next((o for o in (manifest.get("overlays") or []) if o.get("id") == overlay_id), None)
    if not ov:
        raise HTTPException(status_code=404, detail="Overlay not found.")
    html_file = resolve_project_file(proj, ov["html_rel"])
    has_base_video = bool(body.target_file) or (bool(proj.get("source_path")) and Path(proj["source_path"]).exists())
    src_vid = str(resolve_project_file(proj, body.target_file)) if (has_base_video and not body.full_canvas_mp4) else None
    aud_path = str(resolve_project_file(proj, body.audio_file)) if body.audio_file else None
    tw = (load_tweaks(pdir).get("overlays") or {}).get(overlay_id) or {}
    bk = get_brandkit(pdir)
    bg_col = body.bg_color or manifest.get("bg_color") or "#0A0E17"
    render_as_mp4 = body.full_canvas_mp4 or (src_vid is None)
    stem = slug(Path(body.output_name).stem) if body.output_name else f"{Path(src_vid).stem}_{overlay_id}" if src_vid else f"scene_{overlay_id}"
    out_path = pdir / "processed" / f"{stem}.mp4" if (src_vid or render_as_mp4) else pdir / "overlays" / f"{stem}.mov"
    proof_out = pdir / "overlays" / "verify" / f"{overlay_id}_proof.png"
    job = start_background_job(
        "video_render_html_overlay",
        {
            "html_path": str(html_file),
            "out_path": str(out_path),
            "duration_s": float(ov.get("duration_s", 5.0)),
            "width": int(proj.get("width") or 1920),
            "height": int(proj.get("height") or 1080),
            "fps": float(proj.get("fps") or 30.0),
            "tweaks": tw,
            "brandkit": bk,
            "base_video_path": src_vid,
            "start_in_video_s": float(ov.get("start_s", 0.0)),
            "encoder": body.encoder,
            "proof_png": str(proof_out),
            "bg_color": bg_col,
            "audio_path": aud_path,
        },
        project_id=project_id,
    )
    return {"ok": True, "job": job}
