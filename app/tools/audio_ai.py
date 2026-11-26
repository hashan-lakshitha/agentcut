"""AI speech denoising (DeepFilterNet3), sidechain BGM ducking mixer, and -14 LUFS mastering."""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

from app.paths import path_info, to_container_path
from app.tools.ingest import probe_video


def _measure_wav_loudnorm(wav: Path, target_lufs: float, presence_eq: bool) -> dict[str, Any] | None:
    flt = "highpass=f=75"
    if presence_eq:
        flt += ",equalizer=f=2800:t=q:w=1.2:g=1.8"
    flt += f",loudnorm=I={target_lufs}:TP=-1.5:LRA=8:print_format=json"
    proc = subprocess.run(
        ["ffmpeg", "-y", "-hide_banner", "-i", str(wav), "-af", flt, "-f", "null", "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        return None
    m = re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", proc.stderr, re.DOTALL)
    if not m:
        return None
    stats = json.loads(m.group(0))
    try:
        if not math.isfinite(float(stats["input_i"])) or float(stats["input_i"]) <= -70.0:
            return None
    except (KeyError, TypeError, ValueError):
        return None
    return stats


def clean_audio(
    video_path: str,
    out_path: str,
    atten_lim_db: float = 100.0,
    normalize_lufs: float = -14.0,
    presence_eq: bool = True,
) -> dict[str, Any]:
    """Run DeepFilterNet3 AI speech denoiser + -14 LUFS mastering while copying video losslessly."""
    src = to_container_path(video_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")
    out_file = to_container_path(out_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    df_bin = shutil.which("deep-filter") or "/usr/local/bin/deep-filter"
    if not Path(df_bin).exists():
        raise RuntimeError(f"deep-filter binary not found at {df_bin}")

    meta = probe_video(str(src), detect_silences=False, detect_cuts=False)
    has_video = meta["video"]["width"] is not None

    with tempfile.TemporaryDirectory(prefix="df_clean_") as tmpdir:
        tmp = Path(tmpdir)
        raw_wav = tmp / "input_48k.wav"
        df_dir = tmp / "df_out"
        df_dir.mkdir(parents=True, exist_ok=True)

        subprocess.run(
            ["ffmpeg", "-y", "-i", str(src), "-vn", "-ar", "48000", "-ac", "1", "-c:a", "pcm_s16le", str(raw_wav), "-loglevel", "error"],
            check=True,
        )

        df_cmd = [df_bin, "-D", "-o", str(df_dir)]
        if atten_lim_db is not None and 0 < float(atten_lim_db) < 100.0:
            df_cmd.extend(["--atten-lim-db", str(float(atten_lim_db))])
        df_cmd.append(str(raw_wav))
        df_proc = subprocess.run(df_cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if df_proc.returncode != 0:
            raise RuntimeError(f"deep-filter failed:\n{df_proc.stderr[-1200:]}")

        df_wav = df_dir / raw_wav.name
        if not df_wav.exists():
            wavs = list(df_dir.glob("*.wav"))
            if not wavs:
                raise RuntimeError(f"deep-filter produced no WAV output in {df_dir}")
            df_wav = wavs[0]

        a_steps = ["aformat=channel_layouts=stereo", "highpass=f=75"]
        if presence_eq:
            a_steps.append("equalizer=f=2800:t=q:w=1.2:g=1.8")

        stats = _measure_wav_loudnorm(df_wav, float(normalize_lufs), presence_eq)
        if stats:
            a_steps.append(
                f"loudnorm=I={normalize_lufs}:TP=-1.5:LRA=8:measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
                f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
                f"offset={stats['target_offset']}:linear=true"
            )
        else:
            a_steps.append(f"loudnorm=I={normalize_lufs}:TP=-1.5:LRA=8")
        a_steps.append("alimiter=limit=0.84:attack=5:release=50:level=false")
        af_str = ",".join(a_steps)

        if has_video and out_file.suffix.lower() in {".mp4", ".mov", ".mkv"}:
            cmd = [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-i",
                str(src),
                "-i",
                str(df_wav),
                "-map",
                "0:v:0",
                "-map",
                "1:a:0",
                "-c:v",
                "copy",
                "-af",
                af_str,
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-ar",
                "48000",
                "-shortest",
                "-movflags",
                "+faststart",
                str(out_file),
            ]
        else:
            cmd = [
                "ffmpeg",
                "-y",
                "-hide_banner",
                "-i",
                str(df_wav),
                "-af",
                af_str,
                str(out_file),
            ]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            raise RuntimeError(f"Audio remux/master failed:\n{proc.stderr[-1500:]}")

    out_meta = probe_video(str(out_file), detect_silences=False, detect_cuts=False)
    return {
        "ok": True,
        "output": path_info(out_file),
        "video_stream_copied": has_video and out_file.suffix.lower() in {".mp4", ".mov", ".mkv"},
        "loudnorm_input": stats,
        "probe": out_meta,
    }


def mix_bgm_ducked(
    video_path: str,
    music_path: str,
    out_path: str,
    music_db: float = -16.0,
    duck_threshold: float = 0.04,
    duck_ratio: float = 6.0,
    fade_out_s: float = 1.5,
) -> dict[str, Any]:
    """Mix background music with sidechain ducking under speech while preserving original video."""
    src = to_container_path(video_path).resolve()
    bgm = to_container_path(music_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")
    if not bgm.exists():
        raise FileNotFoundError(f"Music file not found: {music_path}")

    out_file = to_container_path(out_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    meta = probe_video(str(src), detect_silences=False, detect_cuts=False)
    dur = max(1.0, float(meta["duration_s"]))
    fade_st = max(0.0, dur - max(0.2, float(fade_out_s)))

    filter_complex = (
        "[0:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,asplit=2[sp_sc][sp_mix];"
        f"[1:a]aformat=sample_fmts=fltp:sample_rates=48000:channel_layouts=stereo,"
        f"atrim=0:{dur:.3f},asetpts=PTS-STARTPTS,volume={music_db:.1f}dB,"
        f"afade=t=in:st=0:d=0.4,afade=t=out:st={fade_st:.3f}:d={float(fade_out_s):.2f}[bgm_pre];"
        f"[bgm_pre][sp_sc]sidechaincompress=threshold={duck_threshold}:ratio={duck_ratio}:attack=20:release=350:makeup=1[bgm_ducked];"
        "[sp_mix][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
        "alimiter=limit=0.84:attack=5:release=50:level=false[aout]"
    )

    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-i",
        str(src),
        "-stream_loop",
        "-1",
        "-i",
        str(bgm),
        "-filter_complex",
        filter_complex,
        "-map",
        "0:v:0",
        "-map",
        "[aout]",
        "-c:v",
        "copy",
        "-c:a",
        "aac",
        "-b:a",
        "192k",
        "-ar",
        "48000",
        "-movflags",
        "+faststart",
        str(out_file),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"BGM ducking mix failed:\n{proc.stderr[-1500:]}")

    return {
        "ok": True,
        "output": path_info(out_file),
        "probe": probe_video(str(out_file), detect_silences=False, detect_cuts=False),
    }
