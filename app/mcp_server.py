"""Unified Antigravity MCP Server (v2.0.0) exposing all 34 video editing, GPU ASR, highlight clipping, transcript text-cut, HTML frame(t) motion overlay, Motion.md template, frame notes, .cube LUT, AI audio, tracking, TTS, NLE, and QC tools."""

from __future__ import annotations

import argparse
import os
import sys
from typing import Any

from mcp.server.fastmcp import FastMCP
from mcp.server.transport_security import TransportSecuritySettings
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.tools.audio_ai import clean_audio, mix_bgm_ducked
from app.tools.autocut import auto_cut_talking_head
from app.tools.broll import search_download_broll
from app.tools.captions import build_fm_captions, build_unicode_captions, list_fonts
from app.tools.editor import join_talking_head, reframe_or_compress, render_broadcast_edit
from app.tools.highlights import extract_clips, fetch_youtube_heatmap, find_highlights
from app.tools.ingest import download_video, extract_inspect_assets, probe_video
from app.tools.jobs import cancel_background_job, get_job_status, start_background_job
from app.tools.luts import list_luts
from app.tools.master_export import render_master_project
from app.tools.motion_overlay import render_html_overlay_proof, render_html_overlay_video
from app.tools.nle_export import export_otio_timeline
from app.tools.quality import check_video_quality, run_doctor
from app.tools.sinhala_fm import convert_sinhala_fm_tool
from app.tools.smart_reframe import smart_reframe_vertical
from app.tools.templates import apply_motion_template, list_motion_templates
from app.tools.textcut import build_cutlist_from_transcript
from app.tools.transcribe import transcribe_video
from app.tools.tts import generate_tts_async
from app.tools.workspace import (
    add_frame_note,
    get_brandkit,
    list_frame_notes,
    load_tweaks,
    manage_project_versions,
    resolve_frame_note,
    save_brandkit,
)

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

HOST = os.environ.get("VIDEO_AGENT_HOST", "0.0.0.0")
PORT = int(os.environ.get("VIDEO_AGENT_PORT", "8891"))

mcp = FastMCP(
    "video-agent",
    instructions=(
        "AgentCut — Dockerized AI Video Editing Studio & MCP Server (v2.1.0, 38 tools, GPU CUDA/NVENC accelerated). Supports download, "
        "ffprobe/silence/scene probing, DeepFilterNet3 AI speech denoising, sidechain BGM ducking, "
        "scene-aware YuNet face-tracked 9:16 smart reframing (corner PiP + wide-shot safe), Silero VAD auto-jumpcut, "
        "transcript cut-by-text editing, GPU-batched faster-whisper (including baked Moratuwa SinhaSpeech CTranslate2 sinhala_best) + SRT, "
        "long-form highlight discovery (YouTube Most Replayed heatmap + audio peaks + scene cuts + transcript map), "
        "deterministic HTML/3D frame(t) motion overlays & full-canvas faceless MP4 scenes + non-destructive tweaks.json, "
        "12 Sri Lankan Motion.md templates (including 3D & Data-Viz) & BrandKit with native Sinhala FM legacy font support (FMRashmee/FMGanganee/custom .ttf), "
        "visual frame notes with cropped close-ups, immutable project version snapshots, .cube 3D LUT color grading, "
        "lossless/accurate multi-clip extraction, async background jobs, verified Sinhala FM legacy & Unicode "
        "Sinhala/Tamil/English phrase/karaoke ASS captions with PIL glyph proofs, talking-head polish, broadcast finishes, "
        "edge-tts voiceovers, free stock B-roll, OpenTimelineIO (.otio) DaVinci Resolve export with markers, and native QC. "
        "SINHALA FM FONT RULE: Always keep BrandKit fonts.sinhala_font_mode='fm' for Sri Lankan broadcast typography so ispili/papili/kombuwa/rakaranshaya/sanyaka render accurately. "
        "In HTML/3D templates pass normal Sinhala Unicode (AgentCut auto-splits Sinhala runs into <span class='va-fm'> and English/numbers/% into <span class='va-en'>); "
        "for custom HTML or standalone FM text use `sinhala_convert_fm` and inspect its proof PNG; for ASS captions (`captions_build_fm`) wrap English/numbers/symbols in <<EN:...>>. "
        "All paths accept Windows host paths (D:\\video\\..., C:\\Users\\r123t\\Downloads\\...) or container paths (/data/video/...)."
    ),
    host=HOST,
    port=PORT,
    stateless_http=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


@mcp.custom_route("/health", methods=["GET"])
async def health(_request: Request) -> JSONResponse:
    """Container health check endpoint."""
    return JSONResponse({"status": "ok", "service": "video-agent-studio", "version": "2.0.0", "tools": 36})


@mcp.tool()
def video_doctor() -> dict[str, Any]:
    """Check FFmpeg 7/8 (libass/HarfBuzz/NVENC), DeepFilterNet3, YuNet, Silero VAD, CUDA, mounts & fonts."""
    return run_doctor()


@mcp.tool()
def video_download(url: str, out_dir: str, filename: str = "source.mp4") -> dict[str, Any]:
    """Download a remote video URL (Facebook Reel, YouTube, TikTok, etc.) via yt-dlp into out_dir/filename."""
    return download_video(url=url, out_dir=out_dir, filename=filename)


@mcp.tool()
def video_probe(
    video_path: str,
    detect_silences: bool = True,
    detect_cuts: bool = True,
    silence_db: float = -32.0,
    min_silence_s: float = 0.35,
    scene_threshold: float = 8.0,
) -> dict[str, Any]:
    """Inspect video specs, integrated LUFS loudness, silence gaps, and existing scene jump cuts."""
    return probe_video(
        video_path=video_path,
        detect_silences=detect_silences,
        detect_cuts=detect_cuts,
        silence_db=silence_db,
        min_silence_s=min_silence_s,
        scene_threshold=scene_threshold,
    )


@mcp.tool()
def video_extract_inspect(
    video_path: str,
    out_dir: str,
    timestamps: list[float] | None = None,
    contact_sheet: bool = True,
    extract_audio_chunks: bool = False,
    chunk_seconds: int = 20,
) -> dict[str, Any]:
    """Extract still JPG keyframes, a 3x4 contact sheet, and/or MP3 audio listening chunks for inspection."""
    return extract_inspect_assets(
        video_path=video_path,
        out_dir=out_dir,
        timestamps=timestamps,
        contact_sheet=contact_sheet,
        extract_audio_chunks=extract_audio_chunks,
        chunk_seconds=chunk_seconds,
    )


@mcp.tool()
def video_transcribe(
    video_path: str,
    out_dir: str,
    model: str = "small",
    language: str | None = None,
    device: str = "auto",
    batch_size: int = 16,
    use_batched: bool = True,
) -> dict[str, Any]:
    """Run local faster-whisper ('small', 'turbo', 'sinhala_best' [SinhaSpeech], 'sinhala_large', 'tamil_best') -> JSON, takes_packed.md & .srt."""
    return transcribe_video(
        video_path=video_path,
        out_dir=out_dir,
        model=model,
        language=language,
        device=device,
        batch_size=batch_size,
        use_batched=use_batched,
    )


@mcp.tool()
def fonts_list() -> dict[str, Any]:
    """List drop-in custom FM/Unicode/English fonts with style metadata and smart video-style recommendations."""
    return list_fonts()


@mcp.tool()
def captions_build_fm(
    events: list[dict[str, Any]],
    out_ass: str,
    proof_png: str | None = None,
    width: int = 1920,
    height: int = 1080,
    font_file: str | None = None,
    en_font_file: str | None = None,
    font_size: int | None = None,
    margin_v: int | None = None,
    video_style: str | None = None,
    offset_s: float = 0.0,
    preset: str = "broadcast_16_9",
    mode: str = "phrase",
) -> dict[str, Any]:
    """Generate bold legacy Sinhala FM ASS captions with matched bold EN/numbers, smart video_style font selection, custom margin_v & PIL proof."""
    return build_fm_captions(
        events=events,
        out_ass=out_ass,
        proof_png=proof_png,
        width=width,
        height=height,
        font_file=font_file,
        en_font_file=en_font_file,
        font_size=font_size,
        margin_v=margin_v,
        video_style=video_style,
        offset_s=offset_s,
        preset=preset,
        mode=mode,
    )


@mcp.tool()
def captions_build_unicode(
    events: list[dict[str, Any]],
    out_ass: str,
    language: str = "si",
    width: int = 1080,
    height: int = 1920,
    font_file: str | None = None,
    font_size: int | None = None,
    margin_v: int | None = None,
    video_style: str | None = None,
    offset_s: float = 0.0,
    preset: str = "reel_9_16",
    mode: str = "phrase",
) -> dict[str, Any]:
    """Generate Unicode Sinhala/Tamil/English ASS captions ('phrase' or 'karaoke', auto bold EN font, raised player-safe margin_v, Spacing=0 on Indic)."""
    return build_unicode_captions(
        events=events,
        out_ass=out_ass,
        language=language,
        width=width,
        height=height,
        font_file=font_file,
        font_size=font_size,
        margin_v=margin_v,
        video_style=video_style,
        offset_s=offset_s,
        preset=preset,
        mode=mode,
    )


@mcp.tool()
def video_join_talking_head(
    cutlist: dict[str, Any] | str,
    out_path: str,
    ass_path: str | None = None,
    fonts_dir: str | None = None,
    preview: bool = False,
    verify_joints_dir: str | None = None,
    dry_run: bool = False,
    encoder: str = "auto",
) -> dict[str, Any]:
    """Join talking-head segments smoothly (eye-line punch-in, push-in, B-roll, rare dip-white, 30ms fades, ASS last)."""
    return join_talking_head(
        cutlist=cutlist,
        out_path=out_path,
        ass_path=ass_path,
        fonts_dir=fonts_dir,
        preview=preview,
        verify_joints_dir=verify_joints_dir,
        dry_run=dry_run,
        encoder=encoder,
    )


@mcp.tool()
def video_render_broadcast(
    source_path: str,
    out_path: str,
    trim_start: float = 0.0,
    trim_end: float | None = None,
    segments: list[dict[str, Any]] | None = None,
    ass_path: str | None = None,
    fonts_dir: str | None = None,
    color_preset: str = "broadcast_lift",
    custom_grade: str | None = None,
    lut_path: str | None = None,
    color_adjust: dict[str, Any] | None = None,
    add_bottom_scrim: bool = True,
    scrim_spare_right_pip: bool = False,
    progress_bar_color: str | None = "#F5B041",
    normalize_lufs: float = -14.0,
    presence_eq: bool = True,
    crf: int = 18,
    verify_timestamps: list[float] | None = None,
    verify_dir: str | None = None,
    encoder: str = "auto",
) -> dict[str, Any]:
    """Render polished broadcast master: segments/zoom, grade + .cube LUT, PiP-safe bottom scrim, progress bar, -14 LUFS, ASS last."""
    return render_broadcast_edit(
        source_path=source_path,
        out_path=out_path,
        trim_start=trim_start,
        trim_end=trim_end,
        segments=segments,
        ass_path=ass_path,
        fonts_dir=fonts_dir,
        color_preset=color_preset,
        custom_grade=custom_grade,
        lut_path=lut_path,
        color_adjust=color_adjust,
        add_bottom_scrim=add_bottom_scrim,
        scrim_spare_right_pip=scrim_spare_right_pip,
        progress_bar_color=progress_bar_color,
        normalize_lufs=normalize_lufs,
        presence_eq=presence_eq,
        crf=crf,
        verify_timestamps=verify_timestamps,
        verify_dir=verify_dir,
        encoder=encoder,
    )


@mcp.tool()
def video_reframe(
    source_path: str,
    out_path: str,
    target_aspect: str | None = None,
    focus_x: float = 0.50,
    focus_y: float = 0.35,
    crf: int = 20,
    max_bitrate_kbps: int | None = None,
    encoder: str = "auto",
) -> dict[str, Any]:
    """Static anchored aspect crop (9:16, 16:9, 1:1, 4:5) and/or WhatsApp bitrate compression."""
    return reframe_or_compress(
        source_path=source_path,
        out_path=out_path,
        target_aspect=target_aspect,
        focus_x=focus_x,
        focus_y=focus_y,
        crf=crf,
        max_bitrate_kbps=max_bitrate_kbps,
        encoder=encoder,
    )


@mcp.tool()
def video_quality_check(video_path: str) -> dict[str, Any]:
    """Run Kinocut visual/audio quality guardrails and A/V stream sync check."""
    return check_video_quality(video_path=video_path)


@mcp.tool()
def video_clean_audio(
    video_path: str,
    out_path: str,
    atten_lim_db: float = 100.0,
    normalize_lufs: float = -14.0,
    presence_eq: bool = True,
) -> dict[str, Any]:
    """Remove background/crowd/wind noise via DeepFilterNet3 AI denoiser and master audio to -14 LUFS (lossless video copy)."""
    return clean_audio(
        video_path=video_path,
        out_path=out_path,
        atten_lim_db=atten_lim_db,
        normalize_lufs=normalize_lufs,
        presence_eq=presence_eq,
    )


@mcp.tool()
def audio_mix_bgm(
    video_path: str,
    music_path: str,
    out_path: str,
    music_db: float = -16.0,
    duck_threshold: float = 0.04,
    duck_ratio: float = 6.0,
    fade_out_s: float = 1.5,
) -> dict[str, Any]:
    """Mix background music with sidechain ducking under speech while keeping original video stream untouched."""
    return mix_bgm_ducked(
        video_path=video_path,
        music_path=music_path,
        out_path=out_path,
        music_db=music_db,
        duck_threshold=duck_threshold,
        duck_ratio=duck_ratio,
        fade_out_s=fade_out_s,
    )


@mcp.tool()
def video_smart_reframe(
    source_path: str,
    out_path: str,
    target_aspect: str = "9:16",
    sample_stride: int = 3,
    smoothing: float = 0.08,
    deadzone_frac: float = 0.04,
    ignore_corner_pip: bool = True,
    crf: int = 18,
    encoder: str = "auto",
    analyze_only: bool = False,
    scene_cut_threshold: float = 28.0,
    wide_shot_mode: str = "center",
) -> dict[str, Any]:
    """Track primary speaker smoothly with OpenCV YuNet (ignoring corner PiP, snap on scene cuts, safe wide shots) and reframe to 9:16/1:1/4:5."""
    return smart_reframe_vertical(
        source_path=source_path,
        out_path=out_path,
        target_aspect=target_aspect,
        sample_stride=sample_stride,
        smoothing=smoothing,
        deadzone_frac=deadzone_frac,
        ignore_corner_pip=ignore_corner_pip,
        crf=crf,
        encoder=encoder,
        analyze_only=analyze_only,
        scene_cut_threshold=scene_cut_threshold,
        wide_shot_mode=wide_shot_mode,
    )


@mcp.tool()
def video_auto_cut_talking_head(
    source_path: str,
    out_dir: str,
    min_silence_ms: int = 550,
    min_speech_ms: int = 250,
    pad_before_ms: int = 60,
    pad_after_ms: int = 90,
    punch_in_scale: float = 1.13,
    auto_detect_eyeline: bool = True,
    ignore_corner_pip: bool = True,
    render: bool = False,
    out_video: str | None = None,
    verify_joints_dir: str | None = None,
) -> dict[str, Any]:
    """Detect speech segments via Silero VAD + speaker eye-line via YuNet, and build/render a smooth punch-in cutlist."""
    return auto_cut_talking_head(
        source_path=source_path,
        out_dir=out_dir,
        min_silence_ms=min_silence_ms,
        min_speech_ms=min_speech_ms,
        pad_before_ms=pad_before_ms,
        pad_after_ms=pad_after_ms,
        punch_in_scale=punch_in_scale,
        auto_detect_eyeline=auto_detect_eyeline,
        ignore_corner_pip=ignore_corner_pip,
        render=render,
        out_video=out_video,
        verify_joints_dir=verify_joints_dir,
    )


@mcp.tool()
async def audio_tts_generate(
    text: str,
    out_mp3: str,
    voice: str = "si_female",
    rate: str = "+0%",
    pitch: str = "+0Hz",
    timings_json: str | None = None,
) -> dict[str, Any]:
    """Synthesize free Sinhala (si_male/si_female), Tamil (ta_male/ta_female), or English neural voiceover + timings JSON."""
    return await generate_tts_async(
        text=text,
        out_mp3=out_mp3,
        voice=voice,
        rate=rate,
        pitch=pitch,
        timings_json=timings_json,
    )


@mcp.tool()
def broll_search_download(
    query: str,
    out_dir: str,
    provider: str = "auto",
    orientation: str = "portrait",
    max_results: int = 3,
    download: bool = True,
) -> dict[str, Any]:
    """Search Pexels/Pixabay/keyless Wikimedia Commons for B-roll clips matching a topic and download to out_dir."""
    return search_download_broll(
        query=query,
        out_dir=out_dir,
        provider=provider,
        orientation=orientation,
        max_results=max_results,
        download=download,
    )


@mcp.tool()
def video_export_otio(
    cutlist: dict[str, Any] | str,
    out_otio: str,
    timeline_name: str = "VideoAgent_Edit",
) -> dict[str, Any]:
    """Export a Video Agent cutlist into multi-track OpenTimelineIO (.otio) ready to open in DaVinci Resolve 18.5+."""
    return export_otio_timeline(cutlist=cutlist, out_otio=out_otio, timeline_name=timeline_name)


@mcp.tool()
def video_youtube_heatmap(
    url: str,
    threshold: float = 0.65,
    pad_before_s: float = 8.0,
    pad_after_s: float = 12.0,
    max_peaks: int = 8,
) -> dict[str, Any]:
    """Fetch YouTube 'Most Replayed' heatmap peaks, chapters, and caption languages via yt-dlp without downloading."""
    return fetch_youtube_heatmap(
        url=url,
        threshold=threshold,
        pad_before_s=pad_before_s,
        pad_after_s=pad_after_s,
        max_peaks=max_peaks,
    )


@mcp.tool()
def video_find_highlights(
    source: str,
    out_dir: str,
    language: str = "si",
    model: str = "sinhala_best",
    window_s: float = 60.0,
    step_s: float = 20.0,
    top_k: int = 8,
    min_gap_s: float = 25.0,
    detect_scenes: bool = True,
    batch_size: int = 16,
) -> dict[str, Any]:
    """Scan a long video/YouTube URL (audio RMS peaks, burst spikes, scene cuts, YouTube heatmap, GPU batched ASR) and emit highlights_map.md + JSON candidates."""
    return find_highlights(
        source=source,
        out_dir=out_dir,
        language=language,
        model=model,
        window_s=window_s,
        step_s=step_s,
        top_k=top_k,
        min_gap_s=min_gap_s,
        detect_scenes=detect_scenes,
        batch_size=batch_size,
    )


@mcp.tool()
def video_extract_clips(
    source_path: str,
    clips: list[dict[str, Any]],
    out_dir: str,
    accurate_trim: bool = False,
    extract_audio_mp3: bool = True,
    auto_polish_vertical: bool = False,
    ignore_corner_pip: bool = True,
    encoder: str = "auto",
) -> dict[str, Any]:
    """Extract chosen [start, end] segments (lossless stream copy or NVENC/x264 trim) with optional MP3 audio + vertical 9:16 cleanup."""
    return extract_clips(
        source_path=source_path,
        clips=clips,
        out_dir=out_dir,
        accurate_trim=accurate_trim,
        extract_audio_mp3=extract_audio_mp3,
        auto_polish_vertical=auto_polish_vertical,
        ignore_corner_pip=ignore_corner_pip,
        encoder=encoder,
    )


@mcp.tool()
def video_job_start(
    tool_name: str,
    arguments: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Start a long-running Video Agent tool (e.g. video_find_highlights on a 30-min video) asynchronously and return job_id immediately."""
    return start_background_job(tool_name=tool_name, arguments=arguments)


@mcp.tool()
def video_job_status(
    job_id: str | None = None,
) -> dict[str, Any]:
    """Check progress/elapsed/result for a background video job_id, or list all recent background jobs if job_id is omitted."""
    return get_job_status(job_id=job_id)


# ==================== v2.0 STUDIO COLLABORATION, TEXT-CUT, MOTION OVERLAYS & LUTS ====================


@mcp.tool()
def video_notes_list(project_dir: str, status: str = "open") -> dict[str, Any]:
    """List timestamped visual frame notes (with cropped close-up JPG paths for inspection via read_file)."""
    return list_frame_notes(project_dir=project_dir, status=status)


@mcp.tool()
def video_notes_add(
    project_dir: str,
    timestamp_s: float,
    note: str,
    bbox: list[float] | None = None,
    video_path: str | None = None,
    author: str = "agent",
) -> dict[str, Any]:
    """Pin a visual note at timestamp_s (with optional normalized [x,y,w,h] box) and extract a close-up crop JPG."""
    return add_frame_note(
        project_dir=project_dir,
        timestamp_s=timestamp_s,
        note=note,
        bbox=bbox,
        video_path=video_path,
        author=author,
    )


@mcp.tool()
def video_notes_resolve(
    project_dir: str,
    note_id: str,
    resolution: str = "",
    status: str = "resolved",
) -> dict[str, Any]:
    """Mark a visual frame note as resolved, reopen it, or delete it."""
    return resolve_frame_note(project_dir=project_dir, note_id=note_id, resolution=resolution, status=status)


@mcp.tool()
def video_version_manage(
    project_dir: str,
    action: str = "list",
    label: str = "",
    version_id: str | None = None,
) -> dict[str, Any]:
    """Snapshot, list, or non-destructively restore immutable project versions (restoring creates a new version)."""
    return manage_project_versions(project_dir=project_dir, action=action, label=label, version_id=version_id)


@mcp.tool()
def video_brandkit_manage(
    project_dir: str,
    updates: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Get or update a project's declarative BrandKit (colors, Sinhala/Tamil/English fonts, channel handle, safe zones)."""
    if updates:
        return {"ok": True, "brandkit": save_brandkit(project_dir, updates)}
    return {"ok": True, "brandkit": get_brandkit(project_dir)}


@mcp.tool()
def video_build_cutlist_from_transcript(
    source_path: str,
    words: list[dict[str, Any]],
    deleted_word_ids: list[int] | None = None,
    trim_pauses_over_s: float | None = None,
    alternate_punch_in: bool = True,
    punch_in_scale: float = 1.13,
    anchor_x: float = 0.50,
    anchor_y: float = 0.36,
    out_cutlist_path: str | None = None,
) -> dict[str, Any]:
    """Build a zero-drift talking-head cutlist JSON directly from edited word-level transcript selections."""
    return build_cutlist_from_transcript(
        source_path=source_path,
        words=words,
        deleted_word_ids=deleted_word_ids,
        trim_pauses_over_s=trim_pauses_over_s,
        alternate_punch_in=alternate_punch_in,
        punch_in_scale=punch_in_scale,
        anchor_x=anchor_x,
        anchor_y=anchor_y,
        out_cutlist_path=out_cutlist_path,
    )


@mcp.tool()
def video_template_list() -> dict[str, Any]:
    """List built-in declarative Sri Lankan Motion.md HTML frame(t) overlay templates and their editable slots."""
    return list_motion_templates()


@mcp.tool()
def video_template_apply(
    project_dir: str,
    template_id: str,
    params: dict[str, Any] | None = None,
    start_s: float = 0.0,
    duration_s: float | None = None,
    label: str | None = None,
) -> dict[str, Any]:
    """Instantiate a declarative Sri Lankan Motion.md HTML frame(t) overlay into project_dir/overlays/ and register in project.json."""
    return apply_motion_template(
        project_dir=project_dir,
        template_id=template_id,
        params=params,
        start_s=start_s,
        duration_s=duration_s,
        label=label,
    )


@mcp.tool()
def video_render_html_overlay(
    html_path: str,
    out_path: str,
    project_dir: str | None = None,
    overlay_id: str | None = None,
    duration_s: float = 5.0,
    width: int = 1920,
    height: int = 1080,
    fps: float = 30.0,
    base_video_path: str | None = None,
    start_in_video_s: float = 0.0,
    proof_only: bool = False,
    proof_t: float = 1.5,
    encoder: str = "auto",
) -> dict[str, Any]:
    """Render deterministic HTML frame(t) motion overlay (applying tweaks.json + BrandKit) as a proof PNG, transparent .mov/.webm, or composited MP4."""
    tweaks: dict[str, Any] | None = None
    brandkit: dict[str, Any] | None = None
    if project_dir:
        brandkit = get_brandkit(project_dir)
        all_tw = load_tweaks(project_dir).get("overlays") or {}
        if overlay_id and overlay_id in all_tw:
            tweaks = all_tw[overlay_id]
    if proof_only:
        return render_html_overlay_proof(
            html_path=html_path,
            out_png=out_path,
            t=proof_t,
            width=width,
            height=height,
            tweaks=tweaks,
            brandkit=brandkit,
        )
    return render_html_overlay_video(
        html_path=html_path,
        out_path=out_path,
        duration_s=duration_s,
        width=width,
        height=height,
        fps=fps,
        tweaks=tweaks,
        brandkit=brandkit,
        base_video_path=base_video_path,
        start_in_video_s=start_in_video_s,
        encoder=encoder,
    )


@mcp.tool()
def video_luts_list() -> dict[str, Any]:
    """List built-in skin-safe and user-uploaded .cube 3D LUT color grading files."""
    return list_luts()


@mcp.tool()
def video_render_master(
    project_dir: str,
    source_path: str,
    out_path: str,
    include_overlays: bool = True,
    ass_path: str | None = None,
    fonts_dir: str | None = None,
    color_preset: str | None = None,
    lut_path: str | None = None,
    color_adjust: dict[str, Any] | None = None,
    add_bottom_scrim: bool = True,
    scrim_spare_right_pip: bool = False,
    progress_bar_color: str | None = "#F5B041",
    normalize_lufs: float = -14.0,
    encoder: str = "auto",
    run_qc: bool = True,
) -> dict[str, Any]:
    """Unified 1-click Master Export: composes ALL enabled HTML frame(t) overlays + .cube LUT + grade + scrim + ASS last + -14 LUFS + Native QC."""
    return render_master_project(
        project_dir=project_dir,
        source_path=source_path,
        out_path=out_path,
        include_overlays=include_overlays,
        ass_path=ass_path,
        fonts_dir=fonts_dir,
        color_preset=color_preset,
        lut_path=lut_path,
        color_adjust=color_adjust,
        add_bottom_scrim=add_bottom_scrim,
        scrim_spare_right_pip=scrim_spare_right_pip,
        progress_bar_color=progress_bar_color,
        normalize_lufs=normalize_lufs,
        encoder=encoder,
        run_qc=run_qc,
    )


@mcp.tool()
def video_job_cancel(job_id: str) -> dict[str, Any]:
    """Cancel a queued or running background video job cleanly and terminate active child processes."""
    return cancel_background_job(job_id=job_id)


@mcp.tool()
def video_render_motion_scene(
    html_path: str,
    out_mp4: str,
    duration_s: float = 6.0,
    width: int = 1080,
    height: int = 1920,
    fps: float = 30.0,
    bg_color: str = "#0A0E17",
    audio_path: str | None = None,
    project_dir: str | None = None,
    overlay_id: str | None = None,
    encoder: str = "auto",
) -> dict[str, Any]:
    """Render a standalone Full-Canvas Faceless/3D HTML frame(t) motion scene directly to MP4 (optionally muxing voiceover audio at -14 LUFS)."""
    tweaks = {}
    brandkit = None
    if project_dir:
        if overlay_id:
            tweaks = (load_tweaks(project_dir).get("overlays") or {}).get(overlay_id) or {}
        brandkit = get_brandkit(project_dir)
    return render_html_overlay_video(
        html_path=html_path,
        out_path=out_mp4 if out_mp4.lower().endswith(".mp4") else f"{out_mp4}.mp4",
        duration_s=duration_s,
        width=width,
        height=height,
        fps=fps,
        tweaks=tweaks,
        brandkit=brandkit,
        base_video_path=None,
        encoder=encoder,
        bg_color=bg_color,
        audio_path=audio_path,
    )


@mcp.tool()
def sinhala_convert_fm(
    text: str,
    font_filename: str | None = None,
    proof_png: str | None = None,
) -> dict[str, Any]:
    """Convert Sinhala Unicode text into verified FM legacy glyph encoding (FMRashmee/FMGanganee/FMAbhaya) + safe mixed HTML (<span class='va-fm'>/<span class='va-en'>) + optional PIL proof PNG so ispili/papili/kombuwa/rakaranshaya/sanyaka never break."""
    return convert_sinhala_fm_tool(text=text, font_filename=font_filename, proof_png=proof_png)


def main() -> None:
    ap = argparse.ArgumentParser(description="Video Agent Studio + MCP Server (v2.0.0)")
    ap.add_argument("--stdio", action="store_true", help="Run MCP over stdio instead of unified Studio + HTTP server")
    args = ap.parse_args()
    if args.stdio:
        mcp.run(transport="stdio")
    else:
        from app.server import run_server

        run_server()


if __name__ == "__main__":
    main()
