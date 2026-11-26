"""AI media processing routes: highlights, clips, transcribe, audio cleanup, BGM ducking, reframe, auto-cut, textcut, TTS & B-roll."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field

from app.db import get_all_settings, get_project
from app.routes.deps import require_auth, resolve_project_file, slug
from app.tools.jobs import start_background_job
from app.tools.textcut import build_cutlist_from_transcript
from app.tools.workspace import save_manifest

router = APIRouter()


class HighlightsBody(BaseModel):
    target_file: str | None = None
    language: str = "si"
    model: str = "sinhala_best"
    window_s: float = 60.0
    step_s: float = 20.0
    top_k: int = 8
    detect_scenes: bool = True


@router.post("/projects/{project_id}/highlights", dependencies=[Depends(require_auth)])
def api_find_highlights(project_id: str, body: HighlightsBody) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    src = resolve_project_file(proj, body.target_file)
    job = start_background_job(
        "video_find_highlights",
        {
            "source": str(src),
            "out_dir": proj["dir_path"],
            "language": body.language,
            "model": body.model,
            "window_s": body.window_s,
            "step_s": body.step_s,
            "top_k": body.top_k,
            "detect_scenes": body.detect_scenes,
        },
        project_id=project_id,
    )
    return {"ok": True, "job": job}


class ExtractClipsBody(BaseModel):
    target_file: str | None = None
    clips: list[dict[str, Any]]
    accurate_trim: bool = True
    extract_audio_mp3: bool = True
    auto_polish_vertical: bool = False
    ignore_corner_pip: bool = True
    encoder: str = "auto"


@router.post("/projects/{project_id}/extract-clips", dependencies=[Depends(require_auth)])
def api_extract_clips(project_id: str, body: ExtractClipsBody) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    src = resolve_project_file(proj, body.target_file)
    job = start_background_job(
        "video_extract_clips",
        {
            "source_path": str(src),
            "clips": body.clips,
            "out_dir": str(Path(proj["dir_path"]) / "clips"),
            "accurate_trim": body.accurate_trim,
            "extract_audio_mp3": body.extract_audio_mp3,
            "auto_polish_vertical": body.auto_polish_vertical,
            "ignore_corner_pip": body.ignore_corner_pip,
            "encoder": body.encoder,
        },
        project_id=project_id,
    )
    return {"ok": True, "job": job}


class TranscribeBody(BaseModel):
    target_file: str | None = None
    model: str = "sinhala_best"
    language: str | None = "si"
    batch_size: int = 16


@router.post("/projects/{project_id}/transcribe", dependencies=[Depends(require_auth)])
def api_transcribe(project_id: str, body: TranscribeBody) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    src = resolve_project_file(proj, body.target_file)
    job = start_background_job(
        "video_transcribe",
        {
            "video_path": str(src),
            "out_dir": proj["dir_path"],
            "model": body.model,
            "language": body.language or None,
            "batch_size": body.batch_size,
        },
        project_id=project_id,
    )
    return {"ok": True, "job": job}


class CleanAudioBody(BaseModel):
    target_file: str | None = None
    atten_lim_db: float = 100.0
    normalize_lufs: float = -14.0
    presence_eq: bool = True


@router.post("/projects/{project_id}/clean-audio", dependencies=[Depends(require_auth)])
def api_clean_audio(project_id: str, body: CleanAudioBody) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    src = resolve_project_file(proj, body.target_file)
    out_file = Path(proj["dir_path"]) / "processed" / f"{src.stem}_clean.mp4"
    job = start_background_job(
        "video_clean_audio",
        {
            "video_path": str(src),
            "out_path": str(out_file),
            "atten_lim_db": body.atten_lim_db,
            "normalize_lufs": body.normalize_lufs,
            "presence_eq": body.presence_eq,
        },
        project_id=project_id,
    )
    return {"ok": True, "job": job}


@router.post("/projects/{project_id}/mix-bgm", dependencies=[Depends(require_auth)])
async def api_mix_bgm(
    project_id: str,
    music_file: UploadFile = File(...),
    target_file: str = Form(default=""),
    music_db: float = Form(default=-16.0),
    duck_ratio: float = Form(default=6.0),
) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    src = resolve_project_file(proj, target_file or None)
    bgm_dir = Path(proj["dir_path"]) / "bgm"
    bgm_dir.mkdir(parents=True, exist_ok=True)
    bgm_path = bgm_dir / (slug(Path(music_file.filename or "bgm.mp3").stem) + (Path(music_file.filename or ".mp3").suffix or ".mp3"))
    bgm_path.write_bytes(await music_file.read())

    out_file = Path(proj["dir_path"]) / "processed" / f"{src.stem}_bgm.mp4"
    job = start_background_job(
        "audio_mix_bgm",
        {
            "video_path": str(src),
            "music_path": str(bgm_path),
            "out_path": str(out_file),
            "music_db": music_db,
            "duck_ratio": duck_ratio,
        },
        project_id=project_id,
    )
    return {"ok": True, "job": job}


class SmartReframeBody(BaseModel):
    target_file: str | None = None
    target_aspect: str = "9:16"
    ignore_corner_pip: bool = True
    wide_shot_mode: str = "center"
    smoothing: float = 0.08
    encoder: str = "auto"


@router.post("/projects/{project_id}/smart-reframe", dependencies=[Depends(require_auth)])
def api_smart_reframe(project_id: str, body: SmartReframeBody) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    src = resolve_project_file(proj, body.target_file)
    aspect_slug = body.target_aspect.replace(":", "x")
    out_file = Path(proj["dir_path"]) / "processed" / f"{src.stem}_{aspect_slug}.mp4"
    job = start_background_job(
        "video_smart_reframe",
        {
            "source_path": str(src),
            "out_path": str(out_file),
            "target_aspect": body.target_aspect,
            "ignore_corner_pip": body.ignore_corner_pip,
            "wide_shot_mode": body.wide_shot_mode,
            "smoothing": body.smoothing,
            "encoder": body.encoder,
        },
        project_id=project_id,
    )
    return {"ok": True, "job": job}


class AutoCutBody(BaseModel):
    target_file: str | None = None
    min_silence_ms: int = 550
    punch_in_scale: float = 1.13
    ignore_corner_pip: bool = True
    render: bool = True


@router.post("/projects/{project_id}/auto-cut", dependencies=[Depends(require_auth)])
def api_auto_cut(project_id: str, body: AutoCutBody) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    src = resolve_project_file(proj, body.target_file)
    job = start_background_job(
        "video_auto_cut_talking_head",
        {
            "source_path": str(src),
            "out_dir": str(Path(proj["dir_path"]) / "autocut"),
            "min_silence_ms": body.min_silence_ms,
            "punch_in_scale": body.punch_in_scale,
            "ignore_corner_pip": body.ignore_corner_pip,
            "render": body.render,
        },
        project_id=project_id,
    )
    return {"ok": True, "job": job}


class TextCutBuildBody(BaseModel):
    target_file: str | None = None
    words: list[dict[str, Any]]
    deleted_word_ids: list[int] = Field(default_factory=list)
    trim_pauses_over_s: float | None = None
    alternate_punch_in: bool = True
    punch_in_scale: float = 1.13
    render: bool = False
    output_name: str = "textcut_edit.mp4"
    encoder: str = "auto"


@router.post("/projects/{project_id}/textcut", dependencies=[Depends(require_auth)])
def api_textcut(project_id: str, body: TextCutBuildBody) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    src = resolve_project_file(proj, body.target_file)
    pdir = Path(proj["dir_path"])
    cut_path = pdir / "autocut" / "textcut_cutlist.json"
    try:
        built = build_cutlist_from_transcript(
            source_path=str(src),
            words=body.words,
            deleted_word_ids=body.deleted_word_ids,
            trim_pauses_over_s=body.trim_pauses_over_s,
            alternate_punch_in=body.alternate_punch_in,
            punch_in_scale=body.punch_in_scale,
            out_cutlist_path=str(cut_path),
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    save_manifest(
        pdir,
        {
            "active_cutlist_rel": cut_path.relative_to(pdir).as_posix(),
            "textcut": {"deleted_word_ids": body.deleted_word_ids, "trim_pauses_over_s": body.trim_pauses_over_s},
        },
    )
    job = None
    if body.render:
        out_mp4 = pdir / "processed" / (slug(Path(body.output_name).stem) + ".mp4")
        job = start_background_job(
            "video_join_talking_head",
            {
                "cutlist": str(cut_path),
                "out_path": str(out_mp4),
                "verify_joints_dir": str(pdir / "processed" / "verify_joints"),
                "encoder": body.encoder,
            },
            project_id=project_id,
        )
    return {"ok": True, "cut": built, "job": job}


class TtsBody(BaseModel):
    text: str
    voice: str = "si_female"
    rate: str = "+0%"
    pitch: str = "+0Hz"
    filename: str = "voiceover.mp3"


@router.post("/projects/{project_id}/tts", dependencies=[Depends(require_auth)])
def api_tts(project_id: str, body: TtsBody) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    out_mp3 = Path(proj["dir_path"]) / "tts" / (slug(Path(body.filename).stem) + ".mp3")
    job = start_background_job(
        "audio_tts_generate",
        {"text": body.text, "out_mp3": str(out_mp3), "voice": body.voice, "rate": body.rate, "pitch": body.pitch},
        project_id=project_id,
    )
    return {"ok": True, "job": job}


class BrollBody(BaseModel):
    query: str
    orientation: str = "portrait"
    max_results: int = 3
    download: bool = True


@router.post("/projects/{project_id}/broll", dependencies=[Depends(require_auth)])
def api_broll(project_id: str, body: BrollBody) -> dict[str, Any]:
    proj = get_project(project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Project not found.")
    get_all_settings(mask_secrets=False)
    job = start_background_job(
        "broll_search_download",
        {
            "query": body.query,
            "out_dir": str(Path(proj["dir_path"]) / "broll"),
            "orientation": body.orientation,
            "max_results": body.max_results,
            "download": body.download,
        },
        project_id=project_id,
    )
    return {"ok": True, "job": job}
