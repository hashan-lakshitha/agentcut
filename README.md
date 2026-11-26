# AgentCut — AI-Agent Native Video Editing Studio & MCP Server (`v2.0.0`)

Standalone Dockerized **OpenCut-style AI Video Editing Web Studio + 36-Tool MCP Server** (`http://127.0.0.1:8891/`) uniting GPU-accelerated (`CUDA + NVENC`) real-footage editing with collaborative workflows inspired by **OpenCut** (modular NLE editor UI with undo/redo & multi-track timeline), **OpenFilm** (`frame(t)` deterministic HTML overlays, `.cube` 3D LUTs), **Linnea** (zero-token `tweaks.json`, transcript cut-by-text, draw-on-frame AI notes), and **OpenMotion** (declarative `Motion.md` templates, BrandKit, immutable project versions).

## Included MCP Tools — 36 Tools (`http://127.0.0.1:8891/mcp`)

### Core Ingest, Audio AI, Reframing, Captions & Broadcast (24 Tools)
1. `video_doctor` — FFmpeg 7/8 (`libass`/HarfBuzz/NVENC), DeepFilterNet3, YuNet, Silero VAD, baked `SinhaSpeech`, Playwright Chromium motion engine, LUTs, templates, CUDA GPU, mounts & fonts diagnostics.
2. `video_download` — `yt-dlp` downloader (Facebook Reels, YouTube, TikTok, etc.).
3. `video_probe` — `ffprobe` specs + `silencedetect` pauses + `scdet` jump cuts + `ebur128` loudness.
4. `video_extract_inspect` — Keyframe JPGs, `3x4` contact sheets, and MP3 listening chunks.
5. `video_transcribe` — GPU-batched `faster-whisper` (`small`, `turbo`, `sinhala_best` -> baked Moratuwa `SinhaSpeech` CT2, `sinhala_large` -> `livewhisper-si-large-v3`, `tamil_best` -> `large-v3-turbo`) -> JSON, `takes_packed.md`, and `.srt`.
6. `fonts_list` — Custom drop-in `.ttf`/`.otf` fonts in `./fonts` + installed Noto Sinhala/Tamil/Latin fonts.
7. `captions_build_fm` — Sinhala legacy FM ASS captions (`FMRashmee x.ttf`, `<<EN:...>>` inline protection, `phrase` or `karaoke`) + PIL glyph proof PNG.
8. `captions_build_unicode` — Unicode Sinhala (`Noto Sans Sinhala`), Tamil (`Noto Sans Tamil`), and English ASS (`phrase` or `karaoke`, `Spacing=0`).
9. `video_join_talking_head` — Eye-line-locked Punch-in Zoom, Push-in Zoom, B-roll cutaways, rare subtle Dip-to-White, zero-drift `30ms` audio fades, 2-pass `-14 LUFS`, ASS last, `--verify-joints` JPGs.
10. `video_render_broadcast` — Broadcast polish (grade presets + `.cube` 3D LUTs + parametric sliders, PiP-safe bottom scrim, animated gold progress bar, `-14 LUFS`, ASS last).
11. `video_reframe` — Static anchored crop (`9:16`, `16:9`, `1:1`, `4:5`) and WhatsApp size compression.
12. `video_quality_check` — 100% Native FFmpeg + OpenCV quality guardrails (`brightness`, `contrast`, skin-safe saturation, `-14 LUFS`, `av_diff_s`).
13. `video_clean_audio` — DeepFilterNet3 AI speech denoiser + `-14 LUFS` mastering with lossless video stream copy.
14. `audio_mix_bgm` — Sidechain-ducked background music mixer under speech (`sidechaincompress` + `alimiter`).
15. `video_smart_reframe` — YuNet neural face-tracked `16:9` -> `9:16`/`1:1`/`4:5` reframing (`ignore_corner_pip=True`, scene-cut EMA snap, `wide_shot_mode="center"|"blur_bg"`).
16. `video_auto_cut_talking_head` — Silero VAD dead-air trimmer + YuNet eye-line auto-alternating `normal <-> punch_in` cutlist generator & renderer.
17. `audio_tts_generate` — Free neural Sinhala (`si_male`/`si_female`), Tamil (`ta_male`/`ta_female`), and English voiceovers + timings JSON via `edge-tts`.
18. `broll_search_download` — Free stock B-roll fetcher (Pexels/Pixabay or keyless Wikimedia Commons fallback).
19. `video_export_otio` — Multi-track OpenTimelineIO (`.otio`) for DaVinci Resolve 18.5+ (includes `V1`, `V2_Broll`, `V3_Overlays`, Frame Note timeline markers & `A1`).
20. `video_youtube_heatmap` — Fetches YouTube "Most Replayed" heatmap peaks, chapters, and caption languages via `yt-dlp`.
21. `video_find_highlights` — Long-form highlight finder fusing audio RMS + burst spikes, scene cuts, YouTube heatmap, and GPU-batched ASR.
22. `video_extract_clips` — Fast lossless (`-c copy`) or NVENC/x264 multi-clip slicer with `.mp3` check tracks & vertical `9:16` cleanup.
23. `video_job_start` — Non-blocking asynchronous background runner returning `job_id` immediately.
24. `video_job_status` — Status/elapsed/result inspector for background jobs.

### v2.0 Collaboration, Cut-by-Text, HTML `frame(t)` Overlays, Templates, LUTs & Master Export (12 New Tools)
25. `video_notes_list` — List pinned visual frame notes (`open`/`resolved`/`all`) with cropped close-up JPG paths for AI inspection.
26. `video_notes_add` — Pin a timestamped visual note (+ optional `[x,y,w,h]` bounding box) with automatic annotated frame + close-up crop JPG extraction.
27. `video_notes_resolve` — Resolve, reopen, or delete a visual frame note.
28. `video_version_manage` — Snapshot, list, or non-destructively restore immutable project versions (`v001..vNNN` in `versions/`).
29. `video_brandkit_manage` — Get or update per-project `brandkit.json` (colors, Sinhala/Tamil/English fonts, safe zones, channel handle).
30. `video_build_cutlist_from_transcript` — Convert edited word-level transcript selections & pause limits into a zero-drift talking-head cutlist JSON.
31. `video_template_list` — List all 6 built-in Sri Lankan declarative `Motion.md` HTML `frame(t)` templates.
32. `video_template_apply` — Instantiate a `Motion.md` template into `overlays/` and register it in `project.json` (synced live in Studio).
33. `video_render_html_overlay` — Render deterministic HTML `frame(t)` overlay (applying `tweaks.json` + `brandkit.json`) via Playwright Chromium -> FFmpeg RGBA pipe (proof PNG, transparent `.mov`/`.webm`, or composited MP4).
34. `video_luts_list` — List built-in skin-safe `.cube` 3D LUTs (`broadcast_clean`, `warm_documentary`, `teal_cinema`, `crisp_social`) and user-uploaded custom `.cube` LUTs.
35. `video_render_master` — Unified 1-click Master Export compositing trim/cuts, `.cube` 3D LUT + parametric grade, HTML `frame(t)` overlays, bottom scrim, progress bar, `-14 LUFS` audio, and ASS subtitles in a single pipeline.
36. `video_job_cancel` — Gracefully cancel a running background job and terminate any active FFmpeg/Playwright child subprocesses.

See [AGENTS.md](./AGENTS.md) for the end-to-end specialist editing rules.

## Docker Commands

```powershell
cd D:\video-agent

# Default GPU Mode (uses docker-compose.override.yml for NVIDIA RTX 5070 CUDA + NVENC)
docker compose up -d --build

# Portable CPU-only Mode (skips docker-compose.override.yml)
docker compose -f docker-compose.yml up -d --build

# Check Health & Run Unit Tests
docker compose ps
curl.exe http://127.0.0.1:8891/health
docker exec video-agent-mcp pytest -v
```
