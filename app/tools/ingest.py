"""Media download, deep ffprobe/silence/scene/loudness inspection, and frame/audio extraction."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import numpy as np

from app.paths import path_info, to_container_path


def decode_audio_16k(src: Path) -> np.ndarray:
    """Decode any media file audio track to mono 16kHz float32 PCM via FFmpeg (bypasses PyAV version quirks)."""
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-v",
            "error",
            "-i",
            str(src),
            "-vn",
            "-ac",
            "1",
            "-ar",
            "16000",
            "-f",
            "f32le",
            "pipe:1",
        ],
        capture_output=True,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"FFmpeg 16kHz audio decode failed for {src}:\n{proc.stderr.decode('utf-8', errors='replace')[-1000:]}")
    return np.frombuffer(proc.stdout, dtype=np.float32).copy()


def download_video(url: str, out_dir: str, filename: str = "source.mp4") -> dict[str, Any]:
    """Download a remote Reel/YouTube/video URL with yt-dlp and probe the downloaded MP4."""
    dest_dir = to_container_path(out_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)

    stem = Path(filename).stem
    out_template = str(dest_dir / f"{stem}.%(ext)s")
    target_mp4 = dest_dir / f"{stem}.mp4"

    cmd = [
        "yt-dlp",
        "--no-playlist",
        "-f",
        "bv*+ba/b",
        "--merge-output-format",
        "mp4",
        "-o",
        out_template,
        url,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"yt-dlp download failed:\n{proc.stderr[-1500:]}")

    final_file = target_mp4 if target_mp4.exists() else max(dest_dir.glob(f"{stem}.*"), key=lambda p: p.stat().st_mtime)
    meta = probe_video(str(final_file), detect_silences=False, detect_cuts=False)
    return {
        "ok": True,
        "url": url,
        **path_info(final_file),
        "probe": meta,
    }


def probe_video(
    video_path: str,
    detect_silences: bool = True,
    detect_cuts: bool = True,
    silence_db: float = -32.0,
    min_silence_s: float = 0.35,
    scene_threshold: float = 8.0,
) -> dict[str, Any]:
    """Probe video streams, duration, silences, scene jump cuts, and integrated loudness."""
    src = to_container_path(video_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Video not found: {video_path} (resolved: {src})")

    ffp = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(src),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if ffp.returncode != 0:
        raise RuntimeError(f"ffprobe failed:\n{ffp.stderr}")
    raw = json.loads(ffp.stdout)

    vstream = next((s for s in raw.get("streams", []) if s.get("codec_type") == "video"), None)
    astream = next((s for s in raw.get("streams", []) if s.get("codec_type") == "audio"), None)
    fmt = raw.get("format", {})

    duration = float(fmt.get("duration") or (vstream or {}).get("duration") or 0.0)
    size_bytes = int(fmt.get("size") or src.stat().st_size)

    fps_raw = (vstream or {}).get("avg_frame_rate") or (vstream or {}).get("r_frame_rate") or "0/1"
    if fps_raw == "0/0":
        fps_raw = (vstream or {}).get("r_frame_rate") or "30/1"
    fps_val = 0.0
    if "/" in fps_raw:
        n, d = fps_raw.split("/", 1)
        if int(d) != 0:
            fps_val = round(int(n) / int(d), 3)

    result: dict[str, Any] = {
        **path_info(src),
        "duration_s": round(duration, 3),
        "size_mb": round(size_bytes / (1024 * 1024), 2),
        "video": {
            "codec": vstream.get("codec_name") if vstream else None,
            "width": int(vstream["width"]) if vstream else None,
            "height": int(vstream["height"]) if vstream else None,
            "fps_raw": fps_raw,
            "fps": fps_val,
        },
        "audio": {
            "present": astream is not None,
            "codec": astream.get("codec_name") if astream else None,
            "sample_rate": int(astream["sample_rate"]) if astream and astream.get("sample_rate") else None,
            "channels": int(astream["channels"]) if astream and astream.get("channels") else None,
        },
        "loudness": None,
        "silences": [],
        "scene_cuts": [],
    }

    if detect_silences and astream is not None:
        aproc = subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-i",
                str(src),
                "-vn",
                "-af",
                f"silencedetect=noise={silence_db}dB:d={min_silence_s},ebur128=peak=true",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        silences: list[dict[str, float]] = []
        pending_start: float | None = None
        for line in aproc.stderr.splitlines():
            ms = re.search(r"silence_start:\s*([0-9.]+)", line)
            if ms:
                pending_start = float(ms.group(1))
            me = re.search(r"silence_end:\s*([0-9.]+)\s*\|\s*silence_duration:\s*([0-9.]+)", line)
            if me:
                silences.append(
                    {
                        "start": round(pending_start if pending_start is not None else float(me.group(1)) - float(me.group(2)), 3),
                        "end": round(float(me.group(1)), 3),
                        "duration": round(float(me.group(2)), 3),
                    }
                )
                pending_start = None
        result["silences"] = silences

        mi = re.search(r"Integrated loudness:\s*\r?\n\s*I:\s*([-0-9.]+)\s*LUFS", aproc.stderr)
        mp = re.search(r"True peak:\s*\r?\n\s*Peak:\s*([-0-9.]+)\s*dBFS", aproc.stderr)
        if mi or mp:
            result["loudness"] = {
                "integrated_lufs": float(mi.group(1)) if mi else None,
                "true_peak_dbfs": float(mp.group(1)) if mp else None,
            }

    if detect_cuts and vstream is not None:
        vproc = subprocess.run(
            [
                "ffmpeg",
                "-hide_banner",
                "-i",
                str(src),
                "-vf",
                f"scdet=t={scene_threshold}",
                "-an",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        cuts: list[dict[str, float]] = []
        for line in vproc.stderr.splitlines():
            mc = re.search(r"lavfi\.scd\.score:\s*([0-9.]+),\s*lavfi\.scd\.time:\s*([0-9.]+)", line)
            if mc:
                cuts.append({"time": round(float(mc.group(2)), 3), "score": round(float(mc.group(1)), 2)})
        result["scene_cuts"] = cuts

    return result


def extract_inspect_assets(
    video_path: str,
    out_dir: str,
    timestamps: list[float] | None = None,
    contact_sheet: bool = True,
    extract_audio_chunks: bool = False,
    chunk_seconds: int = 20,
) -> dict[str, Any]:
    """Extract still JPG frames, contact sheet, and/or MP3 listening chunks for inspection."""
    src = to_container_path(video_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")
    dest = to_container_path(out_dir)
    dest.mkdir(parents=True, exist_ok=True)

    meta = probe_video(str(src), detect_silences=False, detect_cuts=False)
    duration = float(meta["duration_s"] or 1.0)

    frames: list[dict[str, Any]] = []
    for idx, ts in enumerate(timestamps or [], start=1):
        clamped = max(0.0, min(max(0.0, duration - 0.05), float(ts)))
        jpg = dest / f"frame_{idx:02d}_{clamped:.2f}s.jpg"
        proc = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-ss",
                f"{clamped:.3f}",
                "-i",
                str(src),
                "-frames:v",
                "1",
                "-q:v",
                "2",
                str(jpg),
                "-loglevel",
                "error",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if proc.returncode != 0:
            raise RuntimeError(f"Frame extraction failed at {clamped}s:\n{proc.stderr}")
        frames.append({"timestamp_s": round(clamped, 3), **path_info(jpg)})

    sheet_info: dict[str, str] | None = None
    if contact_sheet and meta["video"]["width"]:
        step = max(0.5, duration / 12.0)
        sheet_jpg = dest / "contact_sheet.jpg"
        proc = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(src),
                "-vf",
                f"fps=1/{step:.4f},scale=480:-2,tile=3x4",
                "-frames:v",
                "1",
                "-q:v",
                "3",
                str(sheet_jpg),
                "-loglevel",
                "error",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        if proc.returncode == 0 and sheet_jpg.exists():
            sheet_info = path_info(sheet_jpg)

    audio_chunks: list[dict[str, Any]] = []
    if extract_audio_chunks and meta["audio"]["present"]:
        full_mp3 = dest / "audio_full.mp3"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-i",
                str(src),
                "-vn",
                "-ac",
                "1",
                "-ar",
                "22050",
                "-b:a",
                "64k",
                str(full_mp3),
                "-loglevel",
                "error",
            ],
            check=True,
        )
        chunk_s = max(5, int(chunk_seconds))
        n_chunks = max(1, int((duration + chunk_s - 0.1) // chunk_s))
        for i in range(n_chunks):
            st = i * chunk_s
            if st >= duration:
                break
            chunk_mp3 = dest / f"chunk_{i:02d}.mp3"
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-ss",
                    str(st),
                    "-t",
                    f"{chunk_s + 0.5}",
                    "-i",
                    str(full_mp3),
                    "-c",
                    "copy",
                    str(chunk_mp3),
                    "-loglevel",
                    "error",
                ],
                check=True,
            )
            audio_chunks.append({"index": i, "start_s": st, **path_info(chunk_mp3)})

    return {
        "source": path_info(src),
        "duration_s": duration,
        "frames": frames,
        "contact_sheet": sheet_info,
        "audio_chunks": audio_chunks,
    }
