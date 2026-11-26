"""Unified 1-Click Master Export Engine: composes active HTML frame(t) overlays (shared Chromium browser) + .cube 3D LUT + color grade + PiP-safe scrim + progress bar + ASS last + 2-pass -14 LUFS."""

from __future__ import annotations

import base64
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from app.paths import esc_filter_path, path_info, to_container_path
from app.tools.editor import (
    COLOR_PRESETS,
    _create_bottom_scrim,
    _detect_video_encoder,
    _extract_frames_at,
    _measure_loudnorm_graph,
    _parse_fps,
)
from app.tools.ingest import probe_video
from app.tools.luts import build_color_filter_chain
from app.tools.motion_overlay import _ensure_playwright, inject_runtime_into_html
from app.tools.quality import check_video_quality
from app.tools.workspace import get_brandkit, load_manifest, load_tweaks


def _render_overlay_batch_movs(
    pdir: Path,
    overlays: list[dict[str, Any]],
    *,
    width: int,
    height: int,
    fps_val: float,
    brandkit: dict[str, Any],
    tweaks_map: dict[str, Any],
    out_tmp_dir: Path,
) -> list[tuple[dict[str, Any], Path]]:
    """Render all enabled HTML frame(t) overlays using a single shared Playwright Chromium instance into transparent ProRes 4444 .mov assets."""
    if not overlays:
        return []
    sync_playwright = _ensure_playwright()
    rendered: list[tuple[dict[str, Any], Path]] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-gpu-sandbox", "--font-render-hinting=none"],
        )
        try:
            ctx = browser.new_context(viewport={"width": int(width), "height": int(height)}, device_scale_factor=1)
            page = ctx.new_page()
            cdp = ctx.new_cdp_session(page)
            cdp.send("Emulation.setDefaultBackgroundColorOverride", {"color": {"r": 0, "g": 0, "b": 0, "a": 0}})

            for ov in overlays:
                html_rel = ov.get("html_rel")
                if not html_rel:
                    continue
                html_file = (pdir / html_rel).resolve()
                if not html_file.exists():
                    continue
                oid = str(ov.get("id", "ov"))
                dur = max(0.1, float(ov.get("duration_s", 3.0)))
                total_frames = max(1, int(round(dur * fps_val)))
                ov_tweaks = tweaks_map.get(oid) or {}

                html_doc = inject_runtime_into_html(
                    html_file.read_text(encoding="utf-8"),
                    tweaks=ov_tweaks,
                    brandkit=brandkit,
                )
                page.set_content(html_doc, wait_until="load")
                page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
                page.evaluate(
                    "async () => { if (window.film && window.film.ready) { await (typeof window.film.ready === 'function' ? window.film.ready() : window.film.ready); } }"
                )
                page.evaluate(
                    "([tw, bk]) => { window.VA.applyBrandKit(bk); window.VA_TWEAKS = tw; }",
                    [ov_tweaks, brandkit],
                )

                mov_out = out_tmp_dir / f"{oid}.mov"
                ff_proc = subprocess.Popen(
                    [
                        "ffmpeg",
                        "-y",
                        "-hide_banner",
                        "-f",
                        "image2pipe",
                        "-vcodec",
                        "png",
                        "-framerate",
                        f"{fps_val:.4f}",
                        "-i",
                        "-",
                        "-c:v",
                        "prores_ks",
                        "-profile:v",
                        "4444",
                        "-pix_fmt",
                        "yuva444p10le",
                        str(mov_out),
                    ],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
                assert ff_proc.stdin is not None
                try:
                    for idx in range(total_frames):
                        t = idx / fps_val
                        page.evaluate(
                            "async (t) => { if (window.film && window.film.frame) await window.film.frame(t); window.VA.applyTweaks(window.VA_TWEAKS, t); }",
                            t,
                        )
                        shot = cdp.send("Page.captureScreenshot", {"format": "png", "fromSurface": True})
                        ff_proc.stdin.write(base64.b64decode(shot["data"]))
                except Exception:
                    ff_proc.kill()
                    raise
                finally:
                    try:
                        ff_proc.stdin.close()
                    except Exception:
                        pass
                    ff_proc.stdin = None

                err_b = ff_proc.stderr.read() if ff_proc.stderr else b""
                ff_proc.wait()
                if ff_proc.returncode != 0:
                    raise RuntimeError(f"Overlay {oid} render failed:\n{(err_b or b'').decode('utf-8', errors='replace')[-1500:]}")
                rendered.append((ov, mov_out))
        finally:
            browser.close()

    return rendered


def render_master_project(
    project_dir: str,
    source_path: str,
    out_path: str,
    *,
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
    presence_eq: bool = True,
    crf: int = 18,
    encoder: str = "auto",
    run_qc: bool = True,
) -> dict[str, Any]:
    """Unified 1-click master render: base video + .cube LUT/color + ALL enabled HTML frame(t) overlays + scrim + progress bar + ASS last + -14 LUFS + Native QC."""
    pdir = to_container_path(project_dir).resolve()
    src = to_container_path(source_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Source video not found: {src}")

    manifest = load_manifest(pdir)
    brandkit = get_brandkit(pdir)
    tweaks_map = (load_tweaks(pdir).get("overlays") or {})
    saved_grade = manifest.get("color_grade") or {}

    meta = probe_video(str(src), detect_silences=False, detect_cuts=False)
    width = int(meta["video"]["width"])
    height = int(meta["video"]["height"])
    fps_expr, fps_val = _parse_fps(meta["video"]["fps_raw"] or "30/1")
    total_dur = float(meta["duration_s"])

    enabled_overlays = [o for o in (manifest.get("overlays") or []) if o.get("enabled", True)] if include_overlays else []

    out_file = to_container_path(out_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="va_master_") as tmp_s:
        tmp_dir = Path(tmp_s)
        ov_clips = _render_overlay_batch_movs(
            pdir,
            enabled_overlays,
            width=width,
            height=height,
            fps_val=fps_val,
            brandkit=brandkit,
            tweaks_map=tweaks_map,
            out_tmp_dir=tmp_dir,
        )

        # Build unified FFmpeg filtergraph
        extra_inputs: list[str] = []
        chain: list[str] = [f"[0:v]setpts=PTS-STARTPTS,fps={fps_expr},setsar=1[v0]"]
        vcur = "v0"
        next_in = 1

        # 1. Color Grade + .cube 3D LUT
        eff_preset = color_preset if color_preset is not None else saved_grade.get("preset", "broadcast_lift")
        eff_lut = lut_path if lut_path is not None else (saved_grade.get("lut_name") or None)
        adj = color_adjust if color_adjust is not None else saved_grade
        grade_str = build_color_filter_chain(
            preset_filter=COLOR_PRESETS.get(str(eff_preset)),
            lut_path=eff_lut,
            exposure=float(adj.get("exposure", 0.0)),
            contrast=float(adj.get("contrast", 1.0)),
            saturation=float(adj.get("saturation", 1.0)),
            warmth=float(adj.get("warmth", 0.0)),
            gamma=float(adj.get("gamma", 1.0)),
            vignette=float(adj.get("vignette", 0.0)),
        )
        if grade_str:
            chain.append(f"[{vcur}]{grade_str}[vgrade]")
            vcur = "vgrade"

        # 2. Bottom Scrim (PiP-safe)
        if add_bottom_scrim:
            scrim_path = tmp_dir / "scrim.png"
            scrim_h = _create_bottom_scrim(scrim_path, width, height, scrim_spare_right_pip)
            extra_inputs.extend(["-i", str(scrim_path)])
            chain.append(f"[{vcur}][{next_in}:v]overlay=x=0:y={height - scrim_h}[vscrim]")
            vcur = "vscrim"
            next_in += 1

        # 3. Composite ALL Enabled HTML frame(t) Motion Overlays at their exact timeline windows
        for idx, (ov, mov_path) in enumerate(ov_clips):
            st = max(0.0, float(ov.get("start_s", 0.0)))
            en = st + max(0.1, float(ov.get("duration_s", 3.0)))
            extra_inputs.extend(["-i", str(mov_path)])
            ov_lbl = f"hov{idx}"
            out_lbl = f"vov{idx}"
            chain.append(f"[{next_in}:v]setpts=PTS-STARTPTS+{st:.4f}/TB,format=rgba[{ov_lbl}]")
            chain.append(
                f"[{vcur}][{ov_lbl}]overlay=x=0:y=0:enable='between(t,{st:.4f},{en:.4f})':eof_action=pass:format=auto[{out_lbl}]"
            )
            vcur = out_lbl
            next_in += 1

        # 4. Top Progress Bar
        if progress_bar_color:
            bar_h = max(6, round(height * 0.0045))
            extra_inputs.extend(
                [
                    "-f",
                    "lavfi",
                    "-i",
                    f"color=c={progress_bar_color}:s={width}x{bar_h}:r={fps_expr}:d={total_dur + 1.0:.2f}",
                ]
            )
            chain.append(f"[{vcur}][{next_in}:v]overlay=x='-w+w*t/{max(0.1, total_dur):.4f}':y=0:shortest=1[vbar]")
            vcur = "vbar"
            next_in += 1

        # 5. Burn Subtitles LAST (Non-negotiable production rule)
        if ass_path:
            ap = to_container_path(ass_path).resolve()
            if not ap.exists():
                raise FileNotFoundError(f"Subtitle file not found: {ap}")
            ass_opt = f"ass='{esc_filter_path(ap)}'"
            if fonts_dir:
                fp = to_container_path(fonts_dir).resolve()
                if fp.exists():
                    ass_opt += f":fontsdir='{esc_filter_path(fp)}'"
            chain.append(f"[{vcur}]{ass_opt}[vsub]")
            vcur = "vsub"

        chain.append(f"[{vcur}]format=yuv420p[vout]")

        # Audio Mastering (-14 LUFS 2-pass if audio stream exists)
        has_audio = bool(meta.get("audio"))
        audio_map: list[str] = []
        stats = None
        if has_audio:
            a_filters = ["[0:a]asetpts=PTS-STARTPTS,aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[a0]"]
            stats = _measure_loudnorm_graph(["-i", str(src)], a_filters, "[a0]", 1, float(normalize_lufs), presence_eq)
            a_steps = ["asetpts=PTS-STARTPTS", "aresample=48000", "aformat=sample_fmts=fltp:channel_layouts=stereo", "highpass=f=75"]
            if presence_eq:
                a_steps.append("equalizer=f=2800:t=q:w=1.2:g=2.0")
            if stats:
                a_steps.append(
                    f"loudnorm=I={normalize_lufs}:TP=-1.5:LRA=7:measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
                    f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
                    f"offset={stats['target_offset']}:linear=true"
                )
            else:
                a_steps.append(f"loudnorm=I={normalize_lufs}:TP=-1.5:LRA=7")
            a_steps.append("alimiter=limit=0.84:attack=5:release=50:level=false")
            chain.append(f"[0:a]{','.join(a_steps)}[aout]")
            audio_map = ["-map", "[aout]", "-c:a", "aac", "-b:a", "192k", "-ar", "48000"]

        enc_args = _detect_video_encoder(encoder, crf=crf, preview=False)
        cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-i",
            str(src),
            *extra_inputs,
            "-filter_complex",
            ";".join(chain),
            "-map",
            "[vout]",
            *audio_map,
            *enc_args,
            "-r",
            fps_expr,
            "-movflags",
            "+faststart",
            str(out_file),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            raise RuntimeError(f"Master export failed:\n{proc.stderr[-2000:]}")

    verify_dir = out_file.parent / "verify"
    ts_list = [min(total_dur * 0.25, 1.5), min(total_dur * 0.75, 5.0)]
    verify_frames = _extract_frames_at(
        out_file,
        [(f"master_{i + 1:02d}_{ts:.1f}s.jpg", ts) for i, ts in enumerate(ts_list)],
        verify_dir,
    )
    qc = check_video_quality(str(out_file)) if run_qc else None

    return {
        "ok": True,
        "output": path_info(out_file),
        "encoder": enc_args[1],
        "overlays_composited": len(ov_clips),
        "lut_applied": eff_lut,
        "ass_applied": bool(ass_path),
        "verify_frames": verify_frames,
        "qc": qc,
        "probe": probe_video(str(out_file), detect_silences=False, detect_cuts=False),
    }
