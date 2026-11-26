"""Silero VAD automatic dead-air trimmer + YuNet eye-line auto-punch-in cutlist generator."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from app.paths import path_info, to_container_path
from app.tools.editor import join_talking_head
from app.tools.ingest import probe_video
from app.tools.smart_reframe import detect_speaker_eyeline


def auto_cut_talking_head(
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
    """Detect speech segments via Silero VAD, pad edges cleanly, alternate normal <-> punch_in, and write cutlist."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    from app.tools.ingest import decode_audio_16k

    src = to_container_path(source_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Source video not found: {source_path}")
    dest_dir = to_container_path(out_dir)
    dest_dir.mkdir(parents=True, exist_ok=True)

    meta = probe_video(str(src), detect_silences=False, detect_cuts=False)
    duration = float(meta["duration_s"])
    if not meta["audio"]["present"]:
        raise RuntimeError(f"Cannot auto-cut by speech; video has no audio track: {src}")

    audio = decode_audio_16k(src)
    vad_opts = VadOptions(
        min_silence_duration_ms=int(min_silence_ms),
        min_speech_duration_ms=int(min_speech_ms),
        speech_pad_ms=0,
    )
    chunks = get_speech_timestamps(audio, vad_opts)

    pad_b = max(0.0, pad_before_ms / 1000.0)
    pad_a = max(0.0, pad_after_ms / 1000.0)

    intervals: list[tuple[float, float]] = []
    for ch in chunks:
        s = max(0.0, float(ch["start"]) / 16000.0 - pad_b)
        e = min(duration, float(ch["end"]) / 16000.0 + pad_a)
        if e - s < 0.08:
            continue
        if intervals and s - intervals[-1][1] < 0.08:
            intervals[-1] = (intervals[-1][0], max(intervals[-1][1], e))
        else:
            intervals.append((s, e))

    if not intervals:
        intervals = [(0.0, duration)]

    eyeline = (
        detect_speaker_eyeline(str(src), sample_frames=12, ignore_corner_pip=ignore_corner_pip)
        if auto_detect_eyeline
        else {"anchor_x": 0.50, "anchor_y": 0.36, "detected": False, "confidence": 0.0}
    )

    segments: list[dict[str, Any]] = []
    for idx, (s, e) in enumerate(intervals):
        mode = "normal" if idx % 2 == 0 else "punch_in"
        seg: dict[str, Any] = {
            "source": str(src),
            "start": round(s, 3),
            "end": round(e, 3),
            "mode": mode,
            "anchor_x": eyeline["anchor_x"],
            "anchor_y": eyeline["anchor_y"],
            "joint_before": "none",
        }
        if mode == "punch_in":
            seg["scale"] = float(punch_in_scale)
        segments.append(seg)

    cutlist: dict[str, Any] = {
        "width": meta["video"]["width"],
        "height": meta["video"]["height"],
        "fps": meta["video"]["fps_raw"] or "30/1",
        "audio_fade_ms": 30,
        "normalize_lufs": -14,
        "presence_eq": True,
        "grade": None,
        "segments": segments,
        "broll_overlays": [],
    }

    cuts_json = dest_dir / "auto_cuts.json"
    cuts_json.write_text(json.dumps(cutlist, ensure_ascii=False, indent=2), encoding="utf-8")

    kept_dur = sum(seg["end"] - seg["start"] for seg in segments)
    resp: dict[str, Any] = {
        "ok": True,
        "cutlist_file": path_info(cuts_json),
        "source_duration_s": round(duration, 2),
        "kept_duration_s": round(kept_dur, 2),
        "trimmed_silence_s": round(max(0.0, duration - kept_dur), 2),
        "segment_count": len(segments),
        "eyeline": eyeline,
        "segments": segments,
    }

    if render:
        out_vid = out_video or str(dest_dir / f"{src.stem}_autocut.mp4")
        vdir = verify_joints_dir or str(dest_dir / "verify_joints")
        render_res = join_talking_head(cutlist=cutlist, out_path=out_vid, verify_joints_dir=vdir)
        resp["render"] = render_res

    return resp
