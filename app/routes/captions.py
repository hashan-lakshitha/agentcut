"""Captions (Sinhala FM legacy + Unicode karaoke) & AI Co-Pilot routes."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.db import get_all_settings, get_project, save_caption_draft
from app.routes.deps import require_auth
from app.tools.captions import build_fm_captions, build_unicode_captions
from app.tools.copilot import ai_clean_captions, ai_pick_highlights, auto_wrap_english_tokens

router = APIRouter()


class CaptionsBuildBody(BaseModel):
    engine: str = "fm"
    mode: str = "phrase"
    language: str = "si"
    preset: str = "broadcast_16_9"
    font_file: str | None = None
    en_font_file: str | None = None
    video_style: str | None = None
    font_size: int | None = None
    margin_v: int | None = None
    width: int = 1920
    height: int = 1080
    offset_s: float = 0.0
    events: list[dict[str, Any]] = Field(default_factory=list)


@router.post("/projects/{project_id}/captions/build", dependencies=[Depends(require_auth)])
def api_build_captions(project_id: str, body: CaptionsBuildBody) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    if not body.events:
        raise HTTPException(status_code=400, detail="Caption events list cannot be empty.")

    cap_dir = Path(proj["dir_path"]) / "captions"
    cap_dir.mkdir(parents=True, exist_ok=True)
    ass_out = cap_dir / f"captions_{body.engine}_{body.mode}.ass"
    proof_out = cap_dir / "verify" / f"captions_{body.engine}_proof.png"

    try:
        if body.engine == "fm":
            res = build_fm_captions(
                events=body.events,
                out_ass=str(ass_out),
                proof_png=str(proof_out),
                width=body.width,
                height=body.height,
                font_file=body.font_file,
                en_font_file=body.en_font_file,
                font_size=body.font_size,
                margin_v=body.margin_v,
                video_style=body.video_style,
                offset_s=body.offset_s,
                preset=body.preset,
                mode=body.mode,
            )
            proof_rel = proof_out.relative_to(Path(proj["dir_path"])).as_posix() if proof_out.exists() else None
        else:
            res = build_unicode_captions(
                events=body.events,
                out_ass=str(ass_out),
                language=body.language,
                width=body.width,
                height=body.height,
                font_file=body.font_file,
                font_size=body.font_size,
                margin_v=body.margin_v,
                video_style=body.video_style,
                offset_s=body.offset_s,
                preset=body.preset,
                mode=body.mode,
            )
            proof_rel = None
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    ass_rel = ass_out.relative_to(Path(proj["dir_path"])).as_posix()
    save_caption_draft(
        project_id,
        engine=body.engine,
        mode=body.mode,
        language=body.language,
        preset=body.preset,
        font_file=res.get("fm_font_file") or res.get("font_file") or body.font_file or "FMBasuru x.ttf",
        events=body.events,
        last_ass_path=ass_rel,
        last_proof_path=proof_rel,
    )
    return {
        "ok": True,
        "result": res,
        "ass_rel_path": ass_rel,
        "ass_url": f"/api/media/{project_id}/{ass_rel}?download=1",
        "proof_rel_path": proof_rel,
        "proof_url": f"/api/media/{project_id}/{proof_rel}" if proof_rel else None,
    }


class AutoWrapBody(BaseModel):
    events: list[dict[str, Any]]


@router.post("/captions/auto-wrap", dependencies=[Depends(require_auth)])
def api_auto_wrap(body: AutoWrapBody) -> dict[str, Any]:
    out = []
    for ev in body.events:
        c = dict(ev)
        c["text"] = auto_wrap_english_tokens(str(ev.get("text", "")))
        out.append(c)
    return {"ok": True, "events": out}


class AiCleanBody(BaseModel):
    events: list[dict[str, Any]]
    language: str = "si"
    wrap_en_for_fm: bool = True


@router.post("/copilot/clean-captions", dependencies=[Depends(require_auth)])
def api_copilot_clean_captions(body: AiCleanBody) -> dict[str, Any]:
    cfg = get_all_settings(mask_secrets=False)
    try:
        return ai_clean_captions(
            body.events,
            language=body.language,
            wrap_en_for_fm=body.wrap_en_for_fm,
            provider=cfg.get("ai_provider", "gemini"),
            api_key=cfg.get("ai_api_key", ""),
            model=cfg.get("ai_model", "gemini-2.5-flash"),
            base_url=cfg.get("ai_base_url", "https://api.openai.com/v1"),
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class AiPickHighlightsBody(BaseModel):
    candidates: list[dict[str, Any]]
    max_picks: int = 4


@router.post("/copilot/pick-highlights", dependencies=[Depends(require_auth)])
def api_copilot_pick_highlights(body: AiPickHighlightsBody) -> dict[str, Any]:
    cfg = get_all_settings(mask_secrets=False)
    try:
        return ai_pick_highlights(
            body.candidates,
            max_picks=body.max_picks,
            provider=cfg.get("ai_provider", "gemini"),
            api_key=cfg.get("ai_api_key", ""),
            model=cfg.get("ai_model", "gemini-2.5-flash"),
            base_url=cfg.get("ai_base_url", "https://api.openai.com/v1"),
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
