"""Video editing engines: talking-head jump-cut smoother, broadcast finisher, and reframer/compressor."""

from __future__ import annotations

import fractions
import json
import math
import os
import re
import subprocess
from functools import lru_cache
from pathlib import Path
from typing import Any

from PIL import Image

from app.paths import esc_filter_path, path_info, to_container_path
from app.tools.ingest import probe_video


COLOR_PRESETS: dict[str, str | None] = {
    "broadcast_lift": (
        "colorbalance=rs=-0.02:gs=0.01:bs=0.02:rm=-0.02:gm=0.01:bm=0.01,"
        "eq=contrast=1.08:brightness=0.04:saturation=1.35:gamma=1.12,"
        "unsharp=5:5:0.45:5:5:0.0"
    ),
    "reel_balance": (
        "colorbalance=rs=-0.04:gs=0.03:bs=0.03:rm=-0.05:gm=0.04:bm=0.03:rh=-0.02:gh=0.01:bh=0.01,"
        "eq=contrast=1.08:saturation=1.06:brightness=-0.01,"
        "unsharp=5:5:0.45:5:5:0.0"
    ),
    "cinematic_warm": (
        "colorbalance=rs=0.03:gs=0.01:bs=-0.04:rm=0.02:gm=0.00:bm=-0.03,"
        "eq=contrast=1.08:saturation=1.12,"
        "unsharp=5:5:0.40:5:5:0.0"
    ),
    "none": None,
}


@lru_cache(maxsize=1)
def _nvenc_works() -> bool:
    """Test whether h264_nvenc hardware encoding actually runs on this container/host."""
    try:
        proc = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "lavfi",
                "-i",
                "color=c=black:s=256x256:d=0.1",
                "-frames:v",
                "1",
                "-c:v",
                "h264_nvenc",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            timeout=6,
        )
        return proc.returncode == 0
    except Exception:
        return False


def _detect_video_encoder(preference: str = "auto", crf: int = 18, preview: bool = False) -> list[str]:
    """Select GPU h264_nvenc when available and requested/auto, else reliable CPU libx264."""
    pref = (preference or os.environ.get("VIDEO_ENCODER", "auto")).strip().lower()
    if pref in {"auto", "nvenc"}:
        if _nvenc_works():
            return ["-c:v", "h264_nvenc", "-preset", "p4" if preview else "p5", "-rc", "vbr", "-cq", str(crf), "-b:v", "0"]
        if pref == "nvenc":
            raise RuntimeError("VIDEO_ENCODER='nvenc' requested, but h264_nvenc failed probe test.")
    preset = "veryfast" if preview else "medium"
    return ["-c:v", "libx264", "-preset", preset, "-crf", str(crf)]


def _parse_fps(value: str | int | float) -> tuple[str, float]:
    if isinstance(value, (int, float)):
        fval = float(value)
        if fval <= 0:
            raise ValueError(f"Invalid fps: {value}")
        if float(fval).is_integer():
            return str(int(fval)), fval
        frac = fractions.Fraction(fval).limit_denominator(1001)
        return f"{frac.numerator}/{frac.denominator}", fval
    text = str(value).strip()
    if "/" in text:
        num, den = text.split("/", 1)
        frac = fractions.Fraction(int(num), int(den))
        if frac <= 0:
            raise ValueError(f"Invalid fps fraction: {value}")
        return f"{frac.numerator}/{frac.denominator}", float(frac)
    fval = float(text)
    if fval <= 0:
        raise ValueError(f"Invalid fps: {value}")
    return text, fval


def _build_video_seg_filter(
    input_ref: str,
    out_label: str,
    seg: dict[str, Any],
    width: int,
    height: int,
    fps_expr: str,
    fps_val: float,
    dur: float,
    pre_chain: str = "",
) -> str:
    mode = str(seg.get("mode", "normal")).strip().lower()
    ax = max(0.0, min(1.0, float(seg.get("anchor_x", 0.50))))
    ay = max(0.0, min(1.0, float(seg.get("anchor_y", 0.36))))

    prefix = f"[{input_ref}]{pre_chain + ',' if pre_chain else ''}setpts=PTS-STARTPTS,fps={fps_expr}"

    if mode == "normal":
        return (
            f"{prefix},"
            f"scale={width}:{height}:flags=lanczos:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1,format=yuv420p[{out_label}]"
        )

    if mode == "punch_in":
        scale = float(seg.get("scale", 1.12))
        if scale <= 1.0:
            scale = 1.12
        sw = max(width, round(width * scale / 2) * 2)
        sh = max(height, round(height * scale / 2) * 2)
        crop_x = max(0, min(sw - width, round(ax * (sw - width))))
        crop_y = max(0, min(sh - height, round(ay * (sh - height))))
        return (
            f"{prefix},"
            f"scale={sw}:{sh}:flags=lanczos:force_original_aspect_ratio=increase,"
            f"crop={sw}:{sh},crop={width}:{height}:{crop_x}:{crop_y},"
            f"setsar=1,format=yuv420p[{out_label}]"
        )

    if mode == "push_in":
        s0 = float(seg.get("scale_start", 1.0))
        s1 = float(seg.get("scale_end", 1.08))
        n_frames = max(1, round(dur * fps_val))
        return (
            f"{prefix},"
            f"scale={width}:{height}:flags=lanczos:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},"
            f"zoompan=z='{s0:.4f}+({s1 - s0:.4f})*min(1,in/{n_frames})':d=1:"
            f"x='iw*{ax:.4f}-(iw/zoom)*{ax:.4f}':"
            f"y='ih*{ay:.4f}-(ih/zoom)*{ay:.4f}':"
            f"s={width}x{height}:fps={fps_expr},setsar=1,format=yuv420p[{out_label}]"
        )

    raise ValueError(f"Unsupported segment mode {mode!r}")


def _measure_loudnorm_graph(
    input_args: list[str],
    audio_filters: list[str],
    concat_inputs: str,
    n_segs: int,
    target_lufs: float,
    presence_eq: bool,
) -> dict[str, Any] | None:
    chain = list(audio_filters)
    chain.append(f"{concat_inputs}concat=n={n_segs}:v=0:a=1[acat]")
    pre = "highpass=f=75"
    if presence_eq:
        pre += ",equalizer=f=2800:t=q:w=1.2:g=1.8"
    chain.append(f"[acat]{pre},loudnorm=I={target_lufs}:TP=-1.5:LRA=8:print_format=json[ameas]")
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        *input_args,
        "-filter_complex",
        ";".join(chain),
        "-map",
        "[ameas]",
        "-f",
        "null",
        "-",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"Pass-1 loudnorm failed:\n{proc.stderr[-1500:]}")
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


def _extract_frames_at(video: Path, timestamps: list[tuple[str, float]], out_dir: Path) -> list[dict[str, Any]]:
    out_dir.mkdir(parents=True, exist_ok=True)
    frames: list[dict[str, Any]] = []
    for name, ts in timestamps:
        jpg = out_dir / name
        proc = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-ss",
                f"{max(0.0, ts):.4f}",
                "-i",
                str(video),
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
            raise RuntimeError(f"Failed extracting {jpg.name}:\n{proc.stderr}")
        frames.append({"name": name, "timestamp_s": round(max(0.0, ts), 3), **path_info(jpg)})
    return frames


def join_talking_head(
    cutlist: dict[str, Any] | str,
    out_path: str,
    ass_path: str | None = None,
    fonts_dir: str | None = None,
    preview: bool = False,
    verify_joints_dir: str | None = None,
    dry_run: bool = False,
    encoder: str = "auto",
) -> dict[str, Any]:
    """Assemble and smooth talking-head cuts with eye-line-locked zoom, micro-fades, and rare dip-to-white."""
    cfg = (
        json.loads(to_container_path(cutlist).read_text(encoding="utf-8"))
        if isinstance(cutlist, str)
        else dict(cutlist)
    )
    segments = cfg.get("segments") or []
    if not segments:
        raise ValueError("cutlist must contain at least one segment in 'segments'.")

    first_src = to_container_path(str(segments[0]["source"])).resolve()
    if not first_src.exists():
        raise FileNotFoundError(f"Source not found: {first_src}")

    probed: dict[str, Any] | None = None
    if not (cfg.get("width") and cfg.get("height") and cfg.get("fps")):
        probed = probe_video(str(first_src), detect_silences=False, detect_cuts=False)
    width = int(cfg.get("width") or probed["video"]["width"])
    height = int(cfg.get("height") or probed["video"]["height"])
    fps_expr, fps_val = _parse_fps(cfg.get("fps") or probed["video"]["fps_raw"] or "30/1")
    fade_ms = float(cfg.get("audio_fade_ms", 30.0))
    fade_s = max(0.005, fade_ms / 1000.0)
    normalize_lufs = cfg.get("normalize_lufs", -14)
    presence_eq = bool(cfg.get("presence_eq", False))
    grade = cfg.get("grade")
    brolls = cfg.get("broll_overlays") or []

    input_args: list[str] = []
    seg_only_input_args: list[str] = []
    video_filters: list[str] = []
    audio_filters: list[str] = []
    warnings: list[str] = []
    cum_t = 0.0
    joint_times: list[float] = []
    flash_joints: list[tuple[int, float, str, int, float]] = []

    for i, seg in enumerate(segments):
        src = to_container_path(str(seg["source"])).resolve()
        if not src.exists():
            raise FileNotFoundError(f"Segment {i} source not found: {src}")
        start = float(seg["start"])
        end = float(seg["end"])
        dur = end - start
        if dur < 0.05:
            raise ValueError(f"Segment {i} duration too short: {dur:.3f}s")

        joint_before = str(seg.get("joint_before", "none")).strip().lower()
        if joint_before not in {"none", "dip_white", "dip_black"}:
            raise ValueError(f"Unsupported joint_before {joint_before!r} in segment {i}")

        if i > 0:
            joint_times.append(cum_t)
            if joint_before in {"dip_white", "dip_black"}:
                flash_frames = int(seg.get("flash_frames", 4))
                flash_opacity = float(seg.get("flash_opacity", 0.60))
                if flash_frames < 3:
                    warnings.append(f"Segment {i}: flash_frames={flash_frames} (<3) can look like a glitch; 4-6 recommended.")
                if flash_opacity > 0.80:
                    warnings.append(f"Segment {i}: flash_opacity={flash_opacity:.2f} (>0.80) is harsh; 0.55-0.65 recommended.")
                flash_joints.append((len(joint_times), cum_t, joint_before, max(2, flash_frames), flash_opacity))
        elif joint_before != "none":
            warnings.append(f"Segment 0 joint_before={joint_before!r} ignored before first clip.")

        seg_args = ["-ss", f"{start:.4f}", "-t", f"{dur:.4f}", "-i", str(src)]
        input_args.extend(seg_args)
        seg_only_input_args.extend(seg_args)

        video_filters.append(_build_video_seg_filter(f"{i}:v", f"v{i}", seg, width, height, fps_expr, fps_val, dur))

        eff_fade = min(fade_s, max(0.005, dur / 4.0))
        fade_out_st = max(0.0, dur - eff_fade)
        audio_filters.append(
            f"[{i}:a]aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"asetpts=PTS-STARTPTS,afade=t=in:st=0:d={eff_fade:.4f},"
            f"afade=t=out:st={fade_out_st:.4f}:d={eff_fade:.4f}[a{i}]"
        )
        cum_t += dur

    dip_white_count = sum(1 for item in flash_joints if item[2] == "dip_white")
    if dip_white_count > 3:
        warnings.append(f"Used {dip_white_count} dip_white transitions; cap at <=3 rare topic jumps.")

    n_segs = len(segments)
    concat_pairs = "".join(f"[v{i}][a{i}]" for i in range(n_segs))
    full_filters: list[str] = list(video_filters) + list(audio_filters)
    full_filters.append(f"{concat_pairs}concat=n={n_segs}:v=1:a=1[vcat][acat]")
    vcur = "vcat"

    if grade:
        full_filters.append(f"[{vcur}]{grade}[vgrade]")
        vcur = "vgrade"

    for b_idx, br in enumerate(brolls):
        b_src = to_container_path(str(br["source"])).resolve()
        if not b_src.exists():
            raise FileNotFoundError(f"B-roll source not found: {b_src}")
        b_sstart = float(br.get("source_start", 0.0))
        b_dur = float(br["duration"])
        b_out_start = float(br["start_in_output"])
        b_out_end = b_out_start + b_dur
        in_idx = n_segs + b_idx
        input_args.extend(["-ss", f"{b_sstart:.4f}", "-t", f"{b_dur:.4f}", "-i", str(b_src)])
        full_filters.append(
            f"[{in_idx}:v]setpts=PTS-STARTPTS,fps={fps_expr},"
            f"scale={width}:{height}:flags=lanczos:force_original_aspect_ratio=increase,"
            f"crop={width}:{height},setsar=1,format=yuv420p,"
            f"setpts=PTS-STARTPTS+{b_out_start:.4f}/TB[br{b_idx}]"
        )
        full_filters.append(
            f"[{vcur}][br{b_idx}]overlay=0:0:eof_action=pass:"
            f"enable='between(t,{b_out_start:.4f},{b_out_end:.4f})'[vbr{b_idx}]"
        )
        vcur = f"vbr{b_idx}"

    for f_idx, (_j_num, t_joint, kind, flash_frames, flash_opacity) in enumerate(flash_joints):
        col = "white" if kind == "dip_white" else "black"
        flash_dur = flash_frames / fps_val
        half = flash_dur / 2.0
        t_start = max(0.0, t_joint - half)
        t_end = t_start + flash_dur
        full_filters.append(
            f"color=c={col}:s={width}x{height}:r={fps_expr}:d={flash_dur:.4f},"
            f"format=rgba,fade=t=in:st=0:d={half:.4f}:alpha=1,"
            f"fade=t=out:st={half:.4f}:d={half:.4f}:alpha=1,"
            f"colorchannelmixer=aa={flash_opacity:.3f},"
            f"setpts=PTS-STARTPTS+{t_start:.4f}/TB[fl{f_idx}]"
        )
        full_filters.append(
            f"[{vcur}][fl{f_idx}]overlay=0:0:eof_action=pass:"
            f"enable='between(t,{t_start:.4f},{t_end:.4f})'[vfl{f_idx}]"
        )
        vcur = f"vfl{f_idx}"

    if preview and min(width, height) > 720:
        scale_expr = "720:-2" if height >= width else "-2:720"
        full_filters.append(f"[{vcur}]scale={scale_expr}[vprev]")
        vcur = "vprev"

    if ass_path:
        ap = to_container_path(ass_path).resolve()
        if not ap.exists():
            raise FileNotFoundError(f"Subtitle file not found: {ap}")
        ass_opt = f"ass='{esc_filter_path(ap)}'"
        if fonts_dir:
            fp = to_container_path(fonts_dir).resolve()
            if not fp.exists():
                raise FileNotFoundError(f"Fonts directory not found: {fp}")
            ass_opt += f":fontsdir='{esc_filter_path(fp)}'"
        full_filters.append(f"[{vcur}]{ass_opt}[vsub]")
        vcur = "vsub"

    full_filters.append(f"[{vcur}]format=yuv420p[vout]")

    if dry_run:
        return {
            "dry_run": True,
            "resolution": f"{width}x{height}",
            "fps": fps_expr,
            "expected_duration_s": round(cum_t, 3),
            "joint_times": [round(t, 3) for t in joint_times],
            "warnings": warnings,
            "filter_complex": ";".join(full_filters),
        }

    stats: dict[str, Any] | None = None
    if normalize_lufs is not None:
        concat_a = "".join(f"[a{i}]" for i in range(n_segs))
        stats = _measure_loudnorm_graph(
            seg_only_input_args,
            audio_filters,
            concat_a,
            n_segs,
            float(normalize_lufs),
            presence_eq,
        )

    audio_steps: list[str] = []
    if presence_eq:
        audio_steps.append("highpass=f=75,equalizer=f=2800:t=q:w=1.2:g=1.8")
    elif normalize_lufs is not None:
        audio_steps.append("highpass=f=75")

    if normalize_lufs is not None:
        tgt = float(normalize_lufs)
        if stats:
            audio_steps.append(
                f"loudnorm=I={tgt}:TP=-1.5:LRA=8:measured_I={stats['input_i']}:measured_TP={stats['input_tp']}:"
                f"measured_LRA={stats['input_lra']}:measured_thresh={stats['input_thresh']}:"
                f"offset={stats['target_offset']}:linear=true"
            )
        else:
            audio_steps.append(f"loudnorm=I={tgt}:TP=-1.5:LRA=8")
        audio_steps.append("alimiter=limit=0.84:attack=5:release=50:level=false")

    full_filters.append(f"[acat]{','.join(audio_steps)}[aout]" if audio_steps else "[acat]anull[aout]")

    out_file = to_container_path(out_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    enc_args = _detect_video_encoder(encoder, crf=23 if preview else 18, preview=preview)

    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        *input_args,
        "-filter_complex",
        ";".join(full_filters),
        "-map",
        "[vout]",
        "-map",
        "[aout]",
        *enc_args,
        "-r",
        fps_expr,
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
        raise RuntimeError(f"FFmpeg render failed:\n{proc.stderr[-2000:]}")

    font_lines = [ln for ln in proc.stderr.splitlines() if "fontselect:" in ln or "Loading font" in ln]
    joint_frames: list[dict[str, Any]] = []
    if verify_joints_dir and joint_times:
        vdir = to_container_path(verify_joints_dir)
        ts_pairs: list[tuple[str, float]] = []
        for idx, tj in enumerate(joint_times, start=1):
            ts_pairs.extend(
                [
                    (f"joint_{idx:02d}_pre.jpg", max(0.0, tj - 0.15)),
                    (f"joint_{idx:02d}_at.jpg", tj),
                    (f"joint_{idx:02d}_post.jpg", tj + 0.15),
                ]
            )
        joint_frames = _extract_frames_at(out_file, ts_pairs, vdir)

    out_meta = probe_video(str(out_file), detect_silences=False, detect_cuts=False)
    return {
        "ok": True,
        "output": path_info(out_file),
        "encoder": enc_args[1],
        "warnings": warnings,
        "fontselect_logs": font_lines,
        "loudnorm_input": stats,
        "joint_frames": joint_frames,
        "probe": out_meta,
    }


def _create_bottom_scrim(path: Path, width: int, height: int, spare_right_pip: bool) -> int:
    scrim_h = max(120, round(height * 0.23))
    img = Image.new("RGBA", (width, scrim_h), (0, 0, 0, 0))
    px = img.load()
    x_cut = round(width * 0.79)
    y_cut = round(scrim_h * 0.30)
    for y in range(scrim_h):
        t = y / float(max(1, scrim_h - 1))
        base_a = round(185 * (t ** 3))
        for x in range(width):
            a = base_a
            if spare_right_pip and x > x_cut and y < y_cut:
                hx = min(1.0, (x - x_cut) / max(1.0, width * 0.05))
                vy = 1.0 - (y / float(max(1, y_cut)))
                a = round(a * max(0.0, 1.0 - hx * vy))
            px[x, y] = (6, 8, 12, a)
    img.save(str(path))
    return scrim_h


def render_broadcast_edit(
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
    """Full broadcast polish: segments, push-in zoom, grade, PiP-safe scrim, progress bar, -14 LUFS, ASS LAST."""
    src = to_container_path(source_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Source not found: {src}")
    meta = probe_video(str(src), detect_silences=False, detect_cuts=False)
    width = int(meta["video"]["width"])
    height = int(meta["video"]["height"])
    fps_expr, fps_val = _parse_fps(meta["video"]["fps_raw"] or "30/1")
    src_dur = float(meta["duration_s"])

    seg_list = segments or [{"start": trim_start, "end": trim_end if trim_end is not None else src_dur, "mode": "normal"}]
    n_segs = len(seg_list)

    v_splits = "".join(f"[sv{i}]" for i in range(n_segs))
    a_splits = "".join(f"[sa{i}]" for i in range(n_segs))
    v_filters: list[str] = [f"[0:v]split={n_segs}{v_splits}"]
    a_filters: list[str] = [f"[0:a]asplit={n_segs}{a_splits}"]

    total_dur = 0.0
    for i, seg in enumerate(seg_list):
        st = float(seg["start"])
        en = float(seg.get("end") if seg.get("end") is not None else src_dur)
        dur = en - st
        if dur < 0.05:
            raise ValueError(f"Segment {i} invalid bounds {st} -> {en}")
        v_filters.append(
            _build_video_seg_filter(
                f"sv{i}",
                f"v{i}",
                seg,
                width,
                height,
                fps_expr,
                fps_val,
                dur,
                pre_chain=f"trim=start={st:.4f}:end={en:.4f}",
            )
        )
        fade_in = 0.25 if i == 0 else 0.025
        fade_out = 0.55 if i == n_segs - 1 else 0.025
        a_filters.append(
            f"[sa{i}]atrim=start={st:.4f}:end={en:.4f},asetpts=PTS-STARTPTS,"
            f"aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo,"
            f"afade=t=in:st=0:d={fade_in:.3f},"
            f"afade=t=out:st={max(0.0, dur - fade_out):.3f}:d={fade_out:.3f}[a{i}]"
        )
        total_dur += dur

    concat_pairs = "".join(f"[v{i}][a{i}]" for i in range(n_segs))
    chain: list[str] = v_filters + a_filters
    chain.append(f"{concat_pairs}concat=n={n_segs}:v=1:a=1[vcat][acat]")
    vcur = "vcat"

    if custom_grade is not None:
        grade_str = custom_grade
    else:
        from app.tools.luts import build_color_filter_chain

        adj = color_adjust or {}
        grade_str = build_color_filter_chain(
            preset_filter=COLOR_PRESETS.get(color_preset),
            lut_path=lut_path,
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

    out_file = to_container_path(out_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    extra_inputs: list[str] = []
    next_in = 1

    if add_bottom_scrim:
        scrim_path = out_file.parent / f".{out_file.stem}_scrim.png"
        scrim_h = _create_bottom_scrim(scrim_path, width, height, scrim_spare_right_pip)
        extra_inputs.extend(["-i", str(scrim_path)])
        chain.append(f"[{vcur}][{next_in}:v]overlay=x=0:y={height - scrim_h}[vscrim]")
        vcur = "vscrim"
        next_in += 1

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
        chain.append(f"[{vcur}][{next_in}:v]overlay=x='-w+w*t/{total_dur:.4f}':y=0:shortest=1[vbar]")
        vcur = "vbar"
        next_in += 1

    if ass_path:
        ap = to_container_path(ass_path).resolve()
        if not ap.exists():
            raise FileNotFoundError(f"Subtitle file not found: {ap}")
        ass_opt = f"ass='{esc_filter_path(ap)}'"
        if fonts_dir:
            fp = to_container_path(fonts_dir).resolve()
            if not fp.exists():
                raise FileNotFoundError(f"Fonts directory not found: {fp}")
            ass_opt += f":fontsdir='{esc_filter_path(fp)}'"
        chain.append(f"[{vcur}]{ass_opt}[vsub]")
        vcur = "vsub"

    fade_out_st = max(0.0, total_dur - 0.55)
    chain.append(f"[{vcur}]fade=t=in:st=0:d=0.30,fade=t=out:st={fade_out_st:.3f}:d=0.55,format=yuv420p[vout]")

    concat_a = "".join(f"[a{i}]" for i in range(n_segs))
    stats = _measure_loudnorm_graph(["-i", str(src)], a_filters, concat_a, n_segs, float(normalize_lufs), presence_eq)
    a_steps = ["highpass=f=75"]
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
    chain.append(f"[acat]{','.join(a_steps)}[aout]")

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
        "-map",
        "[aout]",
        *enc_args,
        "-r",
        fps_expr,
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
        raise RuntimeError(f"Broadcast render failed:\n{proc.stderr[-2000:]}")

    font_lines = [ln for ln in proc.stderr.splitlines() if "fontselect:" in ln or "Loading font" in ln]
    vframes: list[dict[str, Any]] = []
    if verify_timestamps:
        vdir = to_container_path(verify_dir) if verify_dir else out_file.parent / "verify"
        pairs = [(f"verify_{idx:02d}_{ts:.1f}s.jpg", float(ts)) for idx, ts in enumerate(verify_timestamps, start=1)]
        vframes = _extract_frames_at(out_file, pairs, vdir)

    return {
        "ok": True,
        "output": path_info(out_file),
        "encoder": enc_args[1],
        "fontselect_logs": font_lines,
        "loudnorm_input": stats,
        "verify_frames": vframes,
        "probe": probe_video(str(out_file), detect_silences=False, detect_cuts=False),
    }


def reframe_or_compress(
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
    src = to_container_path(source_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Source not found: {src}")
    out_file = to_container_path(out_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    aspect_dims = {
        "9:16": (1080, 1920),
        "16:9": (1920, 1080),
        "1:1": (1080, 1080),
        "4:5": (1080, 1350),
    }
    ax = max(0.0, min(1.0, float(focus_x)))
    ay = max(0.0, min(1.0, float(focus_y)))

    vf_parts: list[str] = []
    if target_aspect:
        if target_aspect not in aspect_dims:
            raise ValueError(f"Unsupported target_aspect {target_aspect!r}; choose from {list(aspect_dims)}")
        tw, th = aspect_dims[target_aspect]
        vf_parts.append(
            f"crop=w='min(iw,ih*{tw}/{th})':h='min(ih,iw*{th}/{tw})':"
            f"x='(iw-out_w)*{ax:.3f}':y='(ih-out_h)*{ay:.3f}',"
            f"scale={tw}:{th}:flags=lanczos,setsar=1"
        )
    vf_parts.append("format=yuv420p")

    enc_args = _detect_video_encoder(encoder, crf=crf, preview=False)
    cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-i",
        str(src),
        "-vf",
        ",".join(vf_parts),
        *enc_args,
    ]
    if max_bitrate_kbps:
        k = int(max_bitrate_kbps)
        cmd.extend(["-maxrate", f"{k}k", "-bufsize", f"{k * 2}k"])
    cmd.extend(["-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", str(out_file)])

    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(f"Reframe/compress failed:\n{proc.stderr[-1500:]}")

    return {
        "ok": True,
        "output": path_info(out_file),
        "encoder": enc_args[1],
        "probe": probe_video(str(out_file), detect_silences=False, detect_cuts=False),
    }
