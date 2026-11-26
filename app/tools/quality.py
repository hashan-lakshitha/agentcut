"""100% Native FFmpeg + OpenCV video quality checker, A/V sync verifier, and environment doctor (no kinocut)."""

from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from app.paths import get_fonts_dir, get_mount_pairs, path_info, to_container_path
from app.tools.captions import list_fonts
from app.tools.editor import _nvenc_works
from app.tools.smart_reframe import get_yunet_model_path


def _measure_ebur128(src: Path) -> dict[str, float | None]:
    """Measure integrated LUFS and true peak dBFS via FFmpeg ebur128."""
    proc = subprocess.run(
        [
            "ffmpeg",
            "-hide_banner",
            "-i",
            str(src),
            "-vn",
            "-af",
            "ebur128=peak=true",
            "-f",
            "null",
            "-",
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        return {"integrated_lufs": None, "true_peak_dbfs": None}

    mi = re.search(r"Integrated loudness:\s*\r?\n\s*I:\s*([-0-9.]+)\s*LUFS", proc.stderr)
    mp = re.search(r"True peak:\s*\r?\n\s*Peak:\s*([-0-9.]+)\s*dBFS", proc.stderr)
    return {
        "integrated_lufs": float(mi.group(1)) if mi else None,
        "true_peak_dbfs": float(mp.group(1)) if mp else None,
    }


def _analyze_visual_frames(src: Path, sample_count: int = 12) -> dict[str, Any]:
    """Sample frames with OpenCV to measure brightness, contrast, saturation, and blank/flash frames."""
    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        return {"sampled_frames": 0}

    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    lumas: list[float] = []
    contrasts: list[float] = []
    sats: list[float] = []
    white_glitches = 0
    black_frames = 0

    try:
        if total_frames > 0:
            indices = sorted({int(total_frames * (i + 0.5) / max(1, sample_count)) for i in range(max(1, sample_count))})
            for idx in indices:
                cap.set(cv2.CAP_PROP_POS_FRAMES, min(total_frames - 1, idx))
                ok, frame = cap.read()
                if not ok or frame is None:
                    continue
                small = cv2.resize(frame, (320, 180), interpolation=cv2.INTER_AREA)
                gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
                hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
                mean_luma = float(np.mean(gray))
                std_luma = float(np.std(gray))
                mean_sat = float(np.mean(hsv[:, :, 1]))
                lumas.append(mean_luma)
                contrasts.append(std_luma)
                sats.append(mean_sat)
                if mean_luma >= 248.0 and std_luma <= 4.0:
                    white_glitches += 1
                elif mean_luma <= 6.0 and std_luma <= 4.0:
                    black_frames += 1
        else:
            ok, frame = cap.read()
            if ok and frame is not None:
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
                lumas.append(float(np.mean(gray)))
                contrasts.append(float(np.std(gray)))
                sats.append(float(np.mean(hsv[:, :, 1])))
    finally:
        cap.release()

    if not lumas:
        return {"sampled_frames": 0}

    return {
        "sampled_frames": len(lumas),
        "mean_brightness": round(float(np.mean(lumas)), 2),
        "mean_contrast": round(float(np.mean(contrasts)), 2),
        "mean_saturation": round(float(np.mean(sats)), 2),
        "solid_white_frames": white_glitches,
        "solid_black_frames": black_frames,
    }


def check_video_quality(video_path: str) -> dict[str, Any]:
    """Run 100% native FFmpeg + OpenCV visual/audio quality guardrails and exact A/V stream sync check."""
    src = to_container_path(video_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")

    ffp = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "format=duration,size,bit_rate:stream=codec_type,codec_name,width,height,pix_fmt,duration,nb_frames,avg_frame_rate,sample_rate,channels",
            "-of",
            "json",
            str(src),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if ffp.returncode != 0:
        raise RuntimeError(f"ffprobe failed for {src}:\n{ffp.stderr}")

    raw = json.loads(ffp.stdout)
    streams = raw.get("streams", [])
    vstream = next((s for s in streams if s.get("codec_type") == "video"), None)
    astream = next((s for s in streams if s.get("codec_type") == "audio"), None)

    vdur = float(vstream["duration"]) if vstream and vstream.get("duration") else None
    adur = float(astream["duration"]) if astream and astream.get("duration") else None
    vframes = int(vstream["nb_frames"]) if vstream and vstream.get("nb_frames") else None
    av_diff = round(abs(vdur - adur), 4) if (vdur is not None and adur is not None) else None

    av_sync: dict[str, Any] = {
        "video_duration_s": round(vdur, 4) if vdur is not None else None,
        "audio_duration_s": round(adur, 4) if adur is not None else None,
        "video_frames": vframes,
        "av_diff_s": av_diff,
    }

    checks: list[dict[str, Any]] = []
    recommendations: list[str] = []
    penalties = 0.0

    # 1. Video stream & pixel format check
    if vstream:
        w = int(vstream.get("width") or 0)
        h = int(vstream.get("height") or 0)
        pix = str(vstream.get("pix_fmt") or "")
        codec = str(vstream.get("codec_name") or "")
        pix_ok = pix == "yuv420p"
        res_ok = min(w, h) >= 720
        checks.append(
            {
                "name": "video_format",
                "status": "pass" if (pix_ok and res_ok) else "warn",
                "value": f"{w}x{h} {codec} ({pix})",
                "target": ">=720p yuv420p",
                "message": "Broadcast-compatible video format" if (pix_ok and res_ok) else "Non-standard resolution or pixel format",
            }
        )
        if not pix_ok:
            penalties += 8.0
            recommendations.append("Encode with -pix_fmt yuv420p for universal mobile/social playback.")
        if not res_ok:
            penalties += 6.0
            recommendations.append(f"Resolution {w}x{h} is below 720p.")
    else:
        checks.append({"name": "video_format", "status": "fail", "value": "missing", "target": "video stream", "message": "No video stream found"})
        penalties += 40.0

    # 2. A/V sync check
    if av_diff is not None:
        if av_diff <= 0.08:
            sync_status = "pass"
            sync_msg = f"Tight A/V sync (diff {av_diff:.4f}s)"
        elif av_diff <= 0.20:
            sync_status = "warn"
            sync_msg = f"Minor A/V tail difference ({av_diff:.4f}s)"
            penalties += 6.0
            recommendations.append("Check trim boundaries; A/V stream lengths differ slightly.")
        else:
            sync_status = "fail"
            sync_msg = f"Noticeable A/V drift ({av_diff:.4f}s)"
            penalties += 20.0
            recommendations.append("Re-render with per-segment 30ms afade instead of acrossfade to eliminate A/V drift.")
        checks.append(
            {
                "name": "av_sync",
                "status": sync_status,
                "value": f"{av_diff:.4f}s",
                "target": "<= 0.08s",
                "message": sync_msg,
            }
        )

    # 3. Native OpenCV visual checks (brightness, contrast, saturation, flash frames)
    visual = _analyze_visual_frames(src) if vstream else {"sampled_frames": 0}
    if visual.get("sampled_frames", 0) > 0:
        br = float(visual["mean_brightness"])
        ct = float(visual["mean_contrast"])
        sat = float(visual["mean_saturation"])

        br_status = "pass" if 42.0 <= br <= 210.0 else "warn"
        if br_status != "pass":
            penalties += 8.0
            recommendations.append("Adjust exposure/gamma; video appears too dark or overexposed.")
        checks.append(
            {
                "name": "brightness",
                "status": br_status,
                "value": br,
                "target": "42 - 210 (luma)",
                "message": "Balanced brightness" if br_status == "pass" else f"Brightness outside ideal range ({br})",
            }
        )

        ct_status = "pass" if ct >= 24.0 else "warn"
        if ct_status != "pass":
            penalties += 6.0
            recommendations.append("Low visual contrast detected; consider broadcast_lift or reel_balance preset.")
        checks.append(
            {
                "name": "contrast",
                "status": ct_status,
                "value": ct,
                "target": ">= 24.0 (RMS)",
                "message": "Healthy visual contrast" if ct_status == "pass" else f"Flat contrast ({ct})",
            }
        )

        sat_status = "pass" if sat <= 175.0 else "warn"
        if sat_status != "pass":
            penalties += 8.0
            recommendations.append("High color saturation detected; avoid clipping skin tones.")
        checks.append(
            {
                "name": "color_saturation",
                "status": sat_status,
                "value": sat,
                "target": "<= 175 (skin-safe)",
                "message": "Natural skin-safe color saturation" if sat_status == "pass" else f"Oversaturated ({sat})",
            }
        )

        if visual.get("solid_white_frames", 0) > 0:
            penalties += 12.0
            checks.append(
                {
                    "name": "flash_frames",
                    "status": "warn",
                    "value": visual["solid_white_frames"],
                    "target": "0 solid white frames",
                    "message": "Solid 100% white frame(s) detected in samples",
                }
            )
            recommendations.append("Replace solid white frames with eye-line punch_in or translucent dip_white (0.55-0.65).")

    # 4. Audio loudness & true peak via FFmpeg ebur128
    loudness: dict[str, float | None] = {"integrated_lufs": None, "true_peak_dbfs": None}
    if astream:
        loudness = _measure_ebur128(src)
        lufs = loudness.get("integrated_lufs")
        tp = loudness.get("true_peak_dbfs")
        if lufs is not None and math.isfinite(lufs) and lufs > -70.0:
            lufs_ok = -17.0 <= lufs <= -11.5
            if not lufs_ok:
                penalties += 10.0
                recommendations.append(f"Normalize audio closer to -14 LUFS (measured {lufs:.1f} LUFS).")
            checks.append(
                {
                    "name": "audio_loudness",
                    "status": "pass" if lufs_ok else "warn",
                    "value": f"{lufs:.1f} LUFS",
                    "target": "-17.0 to -11.5 LUFS",
                    "message": "Streaming-ready loudness (-14 LUFS target)" if lufs_ok else f"Loudness {lufs:.1f} LUFS outside target",
                }
            )
        if tp is not None and math.isfinite(tp):
            tp_ok = tp <= -0.3
            if not tp_ok:
                penalties += 8.0
                recommendations.append(f"Audio true peak ({tp:.1f} dBFS) risks clipping; apply alimiter.")
            checks.append(
                {
                    "name": "audio_true_peak",
                    "status": "pass" if tp_ok else "warn",
                    "value": f"{tp:.1f} dBFS",
                    "target": "<= -0.3 dBFS",
                    "message": "Clean true peak headroom" if tp_ok else f"True peak near clipping ({tp:.1f} dBFS)",
                }
            )
    else:
        checks.append(
            {
                "name": "audio_stream",
                "status": "warn",
                "value": "missing",
                "target": "AAC stereo 48kHz",
                "message": "No audio stream present",
            }
        )

    score = round(max(0.0, min(100.0, 100.0 - penalties)), 1)
    all_passed = all(c["status"] == "pass" for c in checks)

    return {
        **path_info(src),
        "engine": "native_ffmpeg_opencv",
        "overall_score": score,
        "all_passed": all_passed,
        "checks": checks,
        "recommendations": recommendations,
        "visual_metrics": visual,
        "loudness": loudness,
        "av_sync": av_sync,
    }


def _check_libass_harfbuzz(ffmpeg_version_stdout: str) -> bool:
    if "--enable-libharfbuzz" in ffmpeg_version_stdout:
        return True
    try:
        flt = subprocess.run(
            ["ffmpeg", "-v", "info", "-f", "lavfi", "-i", "color=c=black:s=64x64:d=0.1", "-vf", "subtitles=/dev/null", "-f", "null", "-"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=5,
        )
        if "HarfBuzz" in flt.stderr or "harfbuzz" in flt.stderr.lower():
            return True
    except Exception:
        pass
    if sys.platform != "win32":
        for _candidate in Path("/lib").rglob("libharfbuzz.so*"):
            return True
        for _candidate in Path("/usr/lib").rglob("libharfbuzz.so*"):
            return True
    return False


def _studio_ui_ready() -> bool:
    candidates = [
        Path("/app/frontend_dist/index.html"),
        Path(__file__).resolve().parent.parent.parent / "frontend" / "dist" / "index.html",
    ]
    return any(p.exists() for p in candidates)


def run_doctor() -> dict[str, Any]:
    """Report FFmpeg 7/8 (libass/HarfBuzz/NVENC), DeepFilterNet3, YuNet, Silero VAD, CUDA, native QC, UI & fonts."""
    ffmpeg_ver = None
    has_libass = False
    has_harfbuzz = False
    has_nvenc_enc = False

    ffp = subprocess.run(["ffmpeg", "-version"], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if ffp.returncode == 0:
        lines = ffp.stdout.splitlines()
        ffmpeg_ver = lines[0] if lines else None
        full = ffp.stdout
        has_libass = "--enable-libass" in full
        has_harfbuzz = _check_libass_harfbuzz(full)
        enc = subprocess.run(["ffmpeg", "-encoders"], capture_output=True, text=True, encoding="utf-8", errors="replace")
        has_nvenc_enc = "h264_nvenc" in enc.stdout

    cuda_devices = 0
    try:
        import ctranslate2

        cuda_devices = int(ctranslate2.get_cuda_device_count())
    except Exception:
        cuda_devices = 0

    df_path = shutil.which("deep-filter") or "/usr/local/bin/deep-filter"
    df_ready = Path(df_path).exists()
    yunet_path = get_yunet_model_path()
    yunet_ready = yunet_path.exists()

    silero_vad_ready = False
    batched_whisper_ready = False
    try:
        import faster_whisper
        from faster_whisper import vad

        silero_vad_ready = hasattr(vad, "get_speech_timestamps")
        batched_whisper_ready = hasattr(faster_whisper, "BatchedInferencePipeline")
    except Exception:
        pass

    sinhaspeech_ready = Path("/app/models/sinhaspeech-small-ct2/model.bin").exists()

    from app.tools.luts import list_luts
    from app.tools.motion_overlay import playwright_available
    from app.tools.templates import MOTION_TEMPLATES

    pw_ready = playwright_available()
    luts_info = list_luts()

    binaries = {
        "ffmpeg": shutil.which("ffmpeg") is not None,
        "ffprobe": shutil.which("ffprobe") is not None,
        "yt_dlp": shutil.which("yt-dlp") is not None,
        "deep_filter": df_ready,
        "fc_list": shutil.which("fc-list") is not None,
        "playwright_chromium": pw_ready,
    }

    pkg_versions: dict[str, str | None] = {}
    for mod_name in ("fastapi", "mcp", "faster_whisper", "yt_dlp", "PIL", "fontTools", "cv2", "edge_tts", "opentimelineio", "requests", "playwright"):
        try:
            mod = __import__(mod_name)
            pkg_versions[mod_name] = getattr(mod, "__version__", "installed")
        except Exception as exc:
            pkg_versions[mod_name] = f"missing ({exc})"

    mounts: list[dict[str, Any]] = []
    for host_str, cont_dir in get_mount_pairs():
        exists = cont_dir.exists()
        writable = os.access(cont_dir, os.W_OK) if exists else False
        mounts.append(
            {
                "host": host_str,
                "container": str(cont_dir),
                "exists": exists,
                "writable": writable,
            }
        )

    return {
        "version": "2.0.0",
        "product": "Video Agent Studio",
        "platform": sys.platform,
        "python": sys.version.split()[0],
        "studio_ui_ready": _studio_ui_ready(),
        "native_qc_ready": True,
        "ffmpeg": {
            "version": ffmpeg_ver,
            "libass": has_libass,
            "libharfbuzz": has_harfbuzz,
            "h264_nvenc_listed": has_nvenc_enc,
            "h264_nvenc_active": _nvenc_works(),
        },
        "ai_capabilities": {
            "deep_filter_ready": df_ready,
            "yunet_model_ready": yunet_ready,
            "yunet_model_path": str(yunet_path),
            "silero_vad_ready": silero_vad_ready,
            "sinhaspeech_ct2_ready": sinhaspeech_ready,
            "batched_whisper_ready": batched_whisper_ready,
            "html_motion_engine_ready": pw_ready,
            "motion_templates_count": len(MOTION_TEMPLATES),
            "luts_count": luts_info["count"],
            "cuda_device_count": cuda_devices,
        },
        "binaries": binaries,
        "packages": pkg_versions,
        "mounts": mounts,
        "fonts_summary": list_fonts(),
        "active_fonts_dir": str(get_fonts_dir()),
    }
