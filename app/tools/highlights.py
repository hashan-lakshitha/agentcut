"""Long-form & Parliament highlight detection (YouTube heatmap, audio peaks, SinhaSpeech, scenes) and fast clip extraction."""

from __future__ import annotations

import json
import math
import re
import subprocess
import time
from pathlib import Path
from typing import Any

import numpy as np

from app.paths import path_info, to_container_path
from app.tools.audio_ai import clean_audio
from app.tools.editor import _detect_video_encoder
from app.tools.ingest import decode_audio_16k, download_video, probe_video
from app.tools.smart_reframe import smart_reframe_vertical
from app.tools.transcribe import transcribe_video


def _fmt_mmss(sec: float) -> str:
    s = max(0, round(float(sec)))
    h = s // 3600
    m = (s % 3600) // 60
    rem = s % 60
    return f"{h:02d}:{m:02d}:{rem:02d}" if h > 0 else f"{m:02d}:{rem:02d}"


def _marker_score(marker: dict[str, Any]) -> float:
    for key in ("value", "intensityScoreNormalized", "heat_score"):
        if key in marker and marker[key] is not None:
            return float(marker[key])
    return 0.0


def _marker_bounds(marker: dict[str, Any], default_step_s: float = 5.0) -> tuple[float, float]:
    if "start_time" in marker and "end_time" in marker:
        return float(marker["start_time"]), float(marker["end_time"])
    if "startMillis" in marker:
        s = float(marker["startMillis"]) / 1000.0
        dur = float(marker.get("durationMillis", default_step_s * 1000.0)) / 1000.0
        return s, s + max(1.0, dur)
    return 0.0, default_step_s


def merge_heatmap_peaks(
    heatmap: list[dict[str, Any]] | None,
    duration_s: float,
    threshold: float = 0.65,
    pad_before_s: float = 8.0,
    pad_after_s: float = 12.0,
    max_peaks: int = 8,
) -> list[dict[str, Any]]:
    """Merge high-intensity heatmap bins into sorted non-overlapping replay peak windows."""
    if not heatmap:
        return []
    raw_hits: list[tuple[float, float, float]] = []
    for bin_item in heatmap:
        sc = _marker_score(bin_item)
        if sc >= threshold:
            s, e = _marker_bounds(bin_item)
            raw_hits.append((max(0.0, s - pad_before_s), min(max(duration_s, e), e + pad_after_s), sc))
    if not raw_hits:
        return []

    raw_hits.sort(key=lambda item: item[0])
    merged: list[list[float]] = [[raw_hits[0][0], raw_hits[0][1], raw_hits[0][2]]]
    for s, e, sc in raw_hits[1:]:
        if s <= merged[-1][1] + 4.0:
            merged[-1][1] = max(merged[-1][1], e)
            merged[-1][2] = max(merged[-1][2], sc)
        else:
            merged.append([s, e, sc])

    merged.sort(key=lambda item: item[2], reverse=True)
    out: list[dict[str, Any]] = []
    for rank, (s, e, sc) in enumerate(merged[: max(1, max_peaks)], start=1):
        out.append(
            {
                "rank": rank,
                "start": round(s, 2),
                "end": round(e, 2),
                "duration_s": round(e - s, 2),
                "peak_score": round(sc, 3),
            }
        )
    return out


def fetch_youtube_heatmap(
    url: str,
    threshold: float = 0.65,
    pad_before_s: float = 8.0,
    pad_after_s: float = 12.0,
    max_peaks: int = 8,
) -> dict[str, Any]:
    """Fetch YouTube Most Replayed heatmap peaks, chapters, and caption languages via yt-dlp without downloading."""
    from yt_dlp import YoutubeDL

    opts = {"skip_download": True, "quiet": True, "no_warnings": True}
    with YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False) or {}

    duration_s = float(info.get("duration") or 0.0)
    heatmap = info.get("heatmap") or []
    chapters = [
        {
            "title": str(ch.get("title") or ""),
            "start": round(float(ch.get("start_time") or 0.0), 2),
            "end": round(float(ch.get("end_time") or 0.0), 2),
        }
        for ch in (info.get("chapters") or [])
    ]
    peaks = merge_heatmap_peaks(
        heatmap=heatmap,
        duration_s=duration_s,
        threshold=threshold,
        pad_before_s=pad_before_s,
        pad_after_s=pad_after_s,
        max_peaks=max_peaks,
    )
    return {
        "ok": True,
        "url": url,
        "video_id": info.get("id"),
        "title": info.get("title"),
        "channel": info.get("channel") or info.get("uploader"),
        "duration_s": round(duration_s, 2),
        "heatmap_available": bool(heatmap),
        "heatmap_bins_count": len(heatmap),
        "peaks": peaks,
        "chapters": chapters,
        "subtitles_langs": sorted((info.get("subtitles") or {}).keys()),
        "auto_captions_langs": sorted((info.get("automatic_captions") or {}).keys())[:25],
        "raw_heatmap": [
            {
                "start": round(_marker_bounds(m)[0], 2),
                "end": round(_marker_bounds(m)[1], 2),
                "value": round(_marker_score(m), 4),
            }
            for m in heatmap
        ],
    }


def _robust_normalize(arr: np.ndarray) -> np.ndarray:
    if len(arr) == 0:
        return arr
    lo = float(np.percentile(arr, 5))
    hi = float(np.percentile(arr, 98))
    if hi - lo < 1e-6:
        return np.full_like(arr, 0.5, dtype=np.float32)
    return np.clip((arr - lo) / (hi - lo), 0.0, 1.0).astype(np.float32)


def compute_audio_energy_profile(audio_16k: np.ndarray, sr: int = 16000) -> dict[str, Any]:
    """Compute per-second RMS loudness and 0.25s burst spike ratios (detects raised voices & desk-thumping)."""
    if audio_16k is None or len(audio_16k) == 0 or sr <= 0:
        return {
            "duration_s": 0.0,
            "per_second_rms_db": [],
            "per_second_energy": [],
            "per_second_spike": [],
            "mean_rms_db": -90.0,
            "peak_rms_db": -90.0,
        }

    samples_per_sec = int(sr)
    n_secs = max(1, math.ceil(len(audio_16k) / samples_per_sec))
    rms_1s = np.zeros(n_secs, dtype=np.float32)
    rms_db_1s = np.zeros(n_secs, dtype=np.float32)
    spike_raw = np.zeros(n_secs, dtype=np.float32)

    q_len = max(1, samples_per_sec // 4)
    all_q_rms: list[float] = []
    for s_idx in range(n_secs):
        seg = audio_16k[s_idx * samples_per_sec : (s_idx + 1) * samples_per_sec]
        if len(seg) == 0:
            continue
        r = float(np.sqrt(np.mean(np.square(seg, dtype=np.float32)) + 1e-12))
        rms_1s[s_idx] = r
        rms_db_1s[s_idx] = float(20.0 * math.log10(max(r, 1e-7)))
        q_vals = []
        for q_i in range(0, len(seg), q_len):
            sub = seg[q_i : q_i + q_len]
            if len(sub) > 0:
                qr = float(np.sqrt(np.mean(np.square(sub, dtype=np.float32)) + 1e-12))
                q_vals.append(qr)
                all_q_rms.append(qr)
        if q_vals:
            spike_raw[s_idx] = max(q_vals)

    median_q = float(np.median(all_q_rms)) if all_q_rms else 1e-6
    spike_ratio = spike_raw / max(median_q, 1e-5)

    energy_norm = _robust_normalize(rms_db_1s)
    spike_norm = _robust_normalize(np.log1p(spike_ratio).astype(np.float32))

    return {
        "duration_s": round(len(audio_16k) / float(sr), 2),
        "per_second_rms_db": [round(float(v), 2) for v in rms_db_1s],
        "per_second_energy": [round(float(v), 3) for v in energy_norm],
        "per_second_spike": [round(float(v), 3) for v in spike_norm],
        "mean_rms_db": round(float(np.mean(rms_db_1s)), 2),
        "peak_rms_db": round(float(np.max(rms_db_1s)), 2),
    }


def _detect_scene_cuts_fast(src: Path, max_fps: float = 2.0, threshold: float = 0.32) -> list[float]:
    """Quick downsampled FFmpeg scene-cut detector (returns list of cut timestamps in seconds)."""
    cmd = [
        "ffmpeg",
        "-v",
        "info",
        "-i",
        str(src),
        "-an",
        "-vf",
        f"fps={max_fps},scale=320:-1,select='gt(scene,{threshold})',showinfo",
        "-f",
        "null",
        "-",
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=90)
    except Exception:
        return []
    cuts = sorted(set(round(float(m), 2) for m in re.findall(r"pts_time:([0-9]+(?:\.[0-9]+)?)", proc.stderr)))
    return cuts


def _snap_to_segment_boundary(target_t: float, boundary_points: list[float], max_shift: float = 8.0) -> float:
    if not boundary_points:
        return target_t
    best = min(boundary_points, key=lambda b: abs(b - target_t))
    return best if abs(best - target_t) <= max_shift else target_t


def score_highlight_windows(
    duration_s: float,
    segments: list[dict[str, Any]],
    energy_profile: dict[str, Any],
    scene_cuts: list[float] | None = None,
    heatmap_bins: list[dict[str, Any]] | None = None,
    window_s: float = 60.0,
    step_s: float = 20.0,
    top_k: int = 8,
    min_gap_s: float = 25.0,
) -> list[dict[str, Any]]:
    """Score sliding windows across audio energy, burst spikes, speech density, and YouTube heatmap, then apply NMS."""
    if duration_s <= 0:
        return []

    eff_window = min(duration_s, max(10.0, float(window_s)))
    eff_step = max(5.0, float(step_s))
    e_arr = np.array(energy_profile.get("per_second_energy") or [0.5], dtype=np.float32)
    sp_arr = np.array(energy_profile.get("per_second_spike") or [0.0], dtype=np.float32)
    cuts = scene_cuts or []
    h_bins = heatmap_bins or []
    seg_starts = [float(s["start"]) for s in segments]
    seg_ends = [float(s["end"]) for s in segments]

    starts: list[float] = []
    cur = 0.0
    while cur < duration_s:
        starts.append(cur)
        if cur + eff_window >= duration_s:
            break
        cur += eff_step
    if not starts:
        starts = [0.0]

    raw_windows: list[dict[str, Any]] = []
    rates: list[float] = []
    for w_s in starts:
        w_e = min(duration_s, w_s + eff_window)
        if w_e - w_s < min(10.0, duration_s * 0.6):
            continue
        i0 = max(0, min(len(e_arr) - 1, int(w_s)))
        i1 = max(i0 + 1, min(len(e_arr), math.ceil(w_e)))
        win_e = e_arr[i0:i1]
        win_sp = sp_arr[i0:i1]
        top_n = max(1, math.ceil(len(win_e) * 0.2))
        top_e = float(np.mean(np.sort(win_e)[-top_n:]))
        energy_score = 0.55 * float(np.mean(win_e)) + 0.45 * top_e
        spike_score = float(np.max(win_sp)) if len(win_sp) else 0.0

        ov_segs = [s for s in segments if float(s["end"]) > w_s and float(s["start"]) < w_e]
        speech_cov = sum(min(w_e, float(s["end"])) - max(w_s, float(s["start"])) for s in ov_segs)
        active_ratio = speech_cov / max(1.0, w_e - w_s)

        tokens = 0
        for s in ov_segs:
            words = s.get("words") or []
            tokens += len(words) if words else len(str(s.get("text", "")).split())
        rate = tokens / max(1.0, w_e - w_s)
        rates.append(rate)

        hm_score = 0.0
        if h_bins:
            ov_hm = [float(b.get("value") or 0.0) for b in h_bins if float(b.get("end", 0)) > w_s and float(b.get("start", 0)) < w_e]
            if ov_hm:
                hm_score = 0.6 * max(ov_hm) + 0.4 * (sum(ov_hm) / len(ov_hm))

        text_excerpt = " ".join(str(s.get("text", "")).strip() for s in ov_segs).strip()
        raw_windows.append(
            {
                "raw_start": w_s,
                "raw_end": w_e,
                "energy_score": energy_score,
                "spike_score": spike_score,
                "speech_rate": rate,
                "active_ratio": active_ratio,
                "heatmap_score": hm_score,
                "excerpt": text_excerpt[:600],
            }
        )

    if not raw_windows:
        return []

    rate_hi = max(rates) if rates else 1.0
    rate_lo = min(rates) if rates else 0.0
    rate_span = max(0.25, rate_hi - rate_lo)

    scored: list[dict[str, Any]] = []
    for item in raw_windows:
        pace_score = max(0.0, min(1.0, (item["speech_rate"] - rate_lo) / rate_span))
        speech_mult = min(1.0, max(0.25, item["active_ratio"] / 0.35)) if segments else 1.0
        if h_bins:
            base = (
                35.0 * item["energy_score"]
                + 20.0 * item["spike_score"]
                + 25.0 * pace_score
                + 20.0 * item["heatmap_score"]
            )
        else:
            base = 42.0 * item["energy_score"] + 23.0 * item["spike_score"] + 35.0 * pace_score
        score = round(min(100.0, max(0.0, base * speech_mult)), 1)

        snapped_s = round(_snap_to_segment_boundary(item["raw_start"], seg_starts, max_shift=8.0), 2)
        snapped_e = round(_snap_to_segment_boundary(item["raw_end"], seg_ends, max_shift=8.0), 2)
        if snapped_e <= snapped_s + 8.0:
            snapped_s, snapped_e = round(item["raw_start"], 2), round(item["raw_end"], 2)

        n_cuts = sum(1 for c in cuts if snapped_s <= c <= snapped_e)
        reasons: list[str] = []
        if item["energy_score"] >= 0.65:
            reasons.append("High Vocal Energy")
        if item["spike_score"] >= 0.72:
            reasons.append("Applause / Burst Peak")
        if pace_score >= 0.65:
            reasons.append("Dense Argument Pace")
        if item["heatmap_score"] >= 0.60:
            reasons.append("YouTube Most Replayed")
        if not reasons:
            reasons.append("Sustained Speech Window")

        scored.append(
            {
                "start": snapped_s,
                "end": snapped_e,
                "duration_s": round(snapped_e - snapped_s, 2),
                "time_range": f"{_fmt_mmss(snapped_s)} - {_fmt_mmss(snapped_e)}",
                "score": score,
                "energy_score": round(item["energy_score"], 3),
                "spike_score": round(item["spike_score"], 3),
                "pace_score": round(pace_score, 3),
                "heatmap_score": round(item["heatmap_score"], 3),
                "scene_cuts_inside": n_cuts,
                "reasons": reasons,
                "excerpt": item["excerpt"],
            }
        )

    scored.sort(key=lambda x: x["score"], reverse=True)
    selected: list[dict[str, Any]] = []
    for cand in scored:
        c_mid = 0.5 * (cand["start"] + cand["end"])
        keep = True
        for prev in selected:
            p_mid = 0.5 * (prev["start"] + prev["end"])
            ov = max(0.0, min(cand["end"], prev["end"]) - max(cand["start"], prev["start"]))
            min_d = max(1.0, min(cand["duration_s"], prev["duration_s"]))
            if abs(c_mid - p_mid) < min_gap_s or (ov / min_d) >= 0.35:
                keep = False
                break
        if keep:
            cand_copy = dict(cand)
            cand_copy["rank"] = len(selected) + 1
            selected.append(cand_copy)
            if len(selected) >= max(1, int(top_k)):
                break
    return selected


def find_highlights(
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
    """Analyze a long video/URL with audio energy peaks, YouTube heatmap, scene cuts, and batched Whisper -> ranked highlight candidates."""
    t0 = time.perf_counter()
    dest = to_container_path(out_dir)
    dest.mkdir(parents=True, exist_ok=True)

    heatmap_info: dict[str, Any] = {"heatmap_available": False, "peaks": [], "chapters": [], "raw_heatmap": []}
    is_url = source.strip().lower().startswith(("http://", "https://"))
    if is_url:
        try:
            heatmap_info = fetch_youtube_heatmap(source)
        except Exception as exc:
            heatmap_info = {"heatmap_available": False, "heatmap_error": str(exc), "peaks": [], "chapters": [], "raw_heatmap": []}
        dl = download_video(source, str(dest), filename="source.mp4")
        src = Path(dl["container_path"]).resolve()
    else:
        src = to_container_path(source).resolve()
        if not src.exists():
            raise FileNotFoundError(f"Source video not found: {source}")

    meta = probe_video(str(src), detect_silences=False, detect_cuts=False)
    duration_s = float(meta["duration_s"] or 0.0)
    if not meta["audio"]["present"]:
        raise RuntimeError(f"Cannot analyze highlights without audio stream: {src}")

    audio_16k = decode_audio_16k(src)
    energy_profile = compute_audio_energy_profile(audio_16k, sr=16000)

    asr = transcribe_video(
        video_path=str(src),
        out_dir=str(dest),
        model=model,
        language=language or None,
        batch_size=batch_size,
        use_batched=True,
    )
    t_json_path = Path(asr["transcript_json"]["container_path"])
    t_payload = json.loads(t_json_path.read_text(encoding="utf-8"))
    segments = t_payload.get("segments") or []

    scene_cuts = _detect_scene_cuts_fast(src) if detect_scenes else []

    candidates = score_highlight_windows(
        duration_s=duration_s,
        segments=segments,
        energy_profile=energy_profile,
        scene_cuts=scene_cuts,
        heatmap_bins=heatmap_info.get("raw_heatmap") or [],
        window_s=window_s,
        step_s=step_s,
        top_k=top_k,
        min_gap_s=min_gap_s,
    )

    cand_json_path = dest / "highlights_candidates.json"
    map_md_path = dest / "highlights_map.md"
    payload = {
        "source": path_info(src),
        "duration_s": round(duration_s, 2),
        "device": asr["device"],
        "model": asr["model"],
        "batched": asr.get("batched"),
        "fallback_warning": asr.get("fallback_warning"),
        "heatmap_available": bool(heatmap_info.get("heatmap_available")),
        "youtube_peaks": heatmap_info.get("peaks", []),
        "chapters": heatmap_info.get("chapters", []),
        "scene_cuts_count": len(scene_cuts),
        "energy_summary": {
            "mean_rms_db": energy_profile["mean_rms_db"],
            "peak_rms_db": energy_profile["peak_rms_db"],
        },
        "candidates": candidates,
    }
    cand_json_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    # Build concise, high-signal highlights_map.md for Antigravity review
    lines = [
        f"# Highlights Map — {src.stem}",
        f"- **Duration:** `{_fmt_mmss(duration_s)}` ({duration_s:.1f}s)",
        f"- **ASR:** `{asr['model']}` on `{asr['device']}` (`batched={asr.get('batched')}`, `{asr['elapsed_s']}s`, `{len(segments)}` segments)",
        f"- **Audio Energy:** mean `{energy_profile['mean_rms_db']} dBFS`, peak `{energy_profile['peak_rms_db']} dBFS` | **Scene cuts:** `{len(scene_cuts)}` | **YouTube Heatmap:** `{bool(heatmap_info.get('heatmap_available'))}`",
        "",
        "## Top Highlight Candidates",
        "",
    ]
    for c in candidates:
        reasons_txt = ", ".join(c["reasons"])
        lines.extend(
            [
                f"### #{c['rank']} — `{c['time_range']}` (`{c['start']}s -> {c['end']}s`, `{c['duration_s']}s`) | Score: **{c['score']}/100**",
                f"- **Signals:** {reasons_txt} | Energy `{c['energy_score']}`, Spike `{c['spike_score']}`, Pace `{c['pace_score']}`, Heatmap `{c['heatmap_score']}`, Scene cuts inside: `{c['scene_cuts_inside']}`",
                f"- **Transcript:** {c['excerpt'] or '(no speech text decoded)'}",
                "",
            ]
        )

    lines.extend(["## 2-Minute Timeline Overview", ""])
    e_1s = energy_profile.get("per_second_energy") or []
    sp_1s = energy_profile.get("per_second_spike") or []
    hm_bins = heatmap_info.get("raw_heatmap") or []
    block_s = 120.0
    b_start = 0.0
    while b_start < max(duration_s, 1.0):
        b_end = min(duration_s, b_start + block_s)
        i0, i1 = int(b_start), max(int(b_start) + 1, min(len(e_1s), math.ceil(b_end)))
        b_e = float(np.mean(e_1s[i0:i1])) if len(e_1s) > i0 else 0.0
        b_sp = float(np.max(sp_1s[i0:i1])) if len(sp_1s) > i0 else 0.0
        tags: list[str] = []
        if b_e >= 0.65:
            tags.append("HIGH ENERGY")
        if b_sp >= 0.72:
            tags.append("SPIKE")
        if hm_bins and any(float(h.get("value") or 0) >= 0.65 and float(h["end"]) > b_start and float(h["start"]) < b_end for h in hm_bins):
            tags.append("MOST REPLAYED")
        tag_str = f" [{' | '.join(tags)}]" if tags else ""
        b_txt = " ".join(str(s.get("text", "")).strip() for s in segments if float(s["end"]) > b_start and float(s["start"]) < b_end).strip()
        lines.append(f"- **{_fmt_mmss(b_start)} - {_fmt_mmss(b_end)}**{tag_str}: {b_txt[:260]}")
        b_start += block_s

    map_md_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    total_elapsed = round(time.perf_counter() - t0, 2)

    return {
        "ok": True,
        "source": path_info(src),
        "duration_s": round(duration_s, 2),
        "device": asr["device"],
        "model": asr["model"],
        "batched": asr.get("batched"),
        "elapsed_s": total_elapsed,
        "asr_elapsed_s": asr["elapsed_s"],
        "fallback_warning": asr.get("fallback_warning"),
        "heatmap_available": bool(heatmap_info.get("heatmap_available")),
        "candidate_count": len(candidates),
        "candidates": candidates,
        "highlights_map_md": path_info(map_md_path),
        "highlights_candidates_json": path_info(cand_json_path),
        "transcript_json": asr["transcript_json"],
        "srt_file": asr["srt_file"],
    }


def extract_clips(
    source_path: str,
    clips: list[dict[str, Any]],
    out_dir: str,
    accurate_trim: bool = False,
    extract_audio_mp3: bool = True,
    auto_polish_vertical: bool = False,
    ignore_corner_pip: bool = True,
    encoder: str = "auto",
) -> dict[str, Any]:
    """Slice chosen [start, end] windows quickly (lossless copy or NVENC/x264 trim) with optional MP3 + vertical 9:16 polish."""
    if not clips:
        raise ValueError("clips list cannot be empty.")

    src = to_container_path(source_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Source video not found: {source_path}")
    dest = to_container_path(out_dir)
    dest.mkdir(parents=True, exist_ok=True)

    results: list[dict[str, Any]] = []
    for idx, spec in enumerate(clips, start=1):
        name = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(spec.get("name") or f"clip_{idx:02d}")).strip("_") or f"clip_{idx:02d}"
        start = float(spec["start"])
        end = float(spec["end"])
        if end <= start:
            raise ValueError(f"Invalid clip bounds for {name}: start={start} >= end={end}")

        clip_mp4 = dest / f"{name}.mp4"
        if accurate_trim:
            enc_args = _detect_video_encoder(encoder, crf=18)
            cmd = [
                "ffmpeg",
                "-y",
                "-ss",
                f"{start:.3f}",
                "-to",
                f"{end:.3f}",
                "-i",
                str(src),
                *enc_args,
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-movflags",
                "+faststart",
                str(clip_mp4),
            ]
        else:
            cmd = [
                "ffmpeg",
                "-y",
                "-ss",
                f"{start:.3f}",
                "-to",
                f"{end:.3f}",
                "-i",
                str(src),
                "-c",
                "copy",
                "-avoid_negative_ts",
                "make_zero",
                str(clip_mp4),
            ]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        if proc.returncode != 0:
            raise RuntimeError(f"Clip extraction failed for {name}:\n{proc.stderr[-1500:]}")

        entry: dict[str, Any] = {
            "name": name,
            "start": round(start, 3),
            "end": round(end, 3),
            "accurate_trim": accurate_trim,
            "clip": path_info(clip_mp4),
            "probe": probe_video(str(clip_mp4), detect_silences=False, detect_cuts=False),
        }

        if extract_audio_mp3:
            mp3_out = dest / f"{name}.mp3"
            aproc = subprocess.run(
                ["ffmpeg", "-y", "-i", str(clip_mp4), "-vn", "-ac", "1", "-ar", "24000", "-b:a", "64k", str(mp3_out)],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
            if aproc.returncode == 0 and mp3_out.exists():
                entry["audio_mp3"] = path_info(mp3_out)

        if auto_polish_vertical:
            cleaned_tmp = dest / f"{name}_clean.mp4"
            clean_audio(str(clip_mp4), str(cleaned_tmp))
            vertical_out = dest / f"{name}_vertical_clean.mp4"
            reframed = smart_reframe_vertical(
                source_path=str(cleaned_tmp),
                out_path=str(vertical_out),
                target_aspect="9:16",
                ignore_corner_pip=ignore_corner_pip,
                encoder=encoder,
            )
            cleaned_tmp.unlink(missing_ok=True)
            entry["vertical_clean"] = path_info(vertical_out)
            entry["vertical_probe"] = reframed["probe"]
            entry["median_anchor"] = reframed["median_anchor"]

        results.append(entry)

    return {
        "ok": True,
        "source": path_info(src),
        "clip_count": len(results),
        "clips": results,
    }
