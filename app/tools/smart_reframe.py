"""Neural face eye-line detection and anti-jitter active-speaker 9:16 reframing via OpenCV YuNet."""

from __future__ import annotations

import os
import statistics
import subprocess
from pathlib import Path
from typing import Any

import cv2
import numpy as np

from app.paths import path_info, to_container_path
from app.tools.ingest import probe_video


def get_yunet_model_path() -> Path:
    """Resolve OpenCV YuNet ONNX face detector model path."""
    env_p = os.environ.get("YUNET_MODEL_PATH", "").strip()
    if env_p:
        return Path(env_p)
    return Path("/app/models/face_detection_yunet_2023mar.onnx")


def _is_wide_crowd_shot(
    raw_rows: Any,
    det_w: int,
    det_h: int,
    ignore_corner_pip: bool = True,
    min_face_width_norm: float = 0.045,
) -> bool:
    """Return True when non-PiP faces in frame are only distant small crowd heads (wide shot)."""
    if raw_rows is None or len(raw_rows) == 0:
        return False
    widths: list[float] = []
    for row in raw_rows:
        bx, by, bw, bh = float(row[0]), float(row[1]), float(row[2]), float(row[3])
        cx_n = (bx + bw * 0.5) / det_w
        cy_n = (by + bh * 0.5) / det_h
        w_n = bw / det_w
        if ignore_corner_pip and cx_n > 0.76 and cy_n > 0.55 and w_n < 0.16:
            continue
        widths.append(w_n)
    return bool(widths) and max(widths) < min_face_width_norm


def _render_blur_letterbox(frame_bgr: np.ndarray, tw: int, th: int) -> np.ndarray:
    """Render a full-width landscape frame centered over a blurred vertical canvas for wide shots."""
    ih, iw = frame_bgr.shape[:2]
    scale_bg = max(tw / float(iw), th / float(ih))
    bg_w = max(tw, round(iw * scale_bg))
    bg_h = max(th, round(ih * scale_bg))
    bg = cv2.resize(frame_bgr, (bg_w, bg_h), interpolation=cv2.INTER_AREA)
    bx0 = max(0, (bg_w - tw) // 2)
    by0 = max(0, (bg_h - th) // 2)
    bg_crop = bg[by0 : by0 + th, bx0 : bx0 + tw]
    blurred = cv2.GaussianBlur(bg_crop, (0, 0), sigmaX=24.0)
    canvas = (blurred.astype(np.float32) * 0.58).clip(0, 255).astype(np.uint8)

    fg_h = min(th, max(2, round(tw * ih / float(iw) / 2) * 2))
    fg = cv2.resize(frame_bgr, (tw, fg_h), interpolation=cv2.INTER_LANCZOS4)
    y_top = (th - fg_h) // 2
    canvas[y_top : y_top + fg_h, 0:tw] = fg
    return canvas


def _select_primary_face(
    raw_rows: Any,
    det_w: int,
    det_h: int,
    ignore_corner_pip: bool,
) -> tuple[float, float, float, float] | None:
    """Rank YuNet detections preferring centered hero subjects while ignoring corner PiPs."""
    if raw_rows is None or len(raw_rows) == 0:
        return None

    candidates: list[tuple[float, float, float, float, float]] = []
    fallback: list[tuple[float, float, float, float, float]] = []
    for row in raw_rows:
        bx, by, bw, bh = float(row[0]), float(row[1]), float(row[2]), float(row[3])
        score = float(row[14])
        cx_n = (bx + bw * 0.5) / det_w
        eye_y_n = (by + bh * 0.36) / det_h
        cy_n = (by + bh * 0.5) / det_h
        w_n = bw / det_w
        area_n = (bw * bh) / float(det_w * det_h)
        # Prefer center-composed speakers over near-equal edge bystanders, while large foreground close-ups still win
        center_weight = max(0.30, 1.0 - 1.25 * abs(cx_n - 0.5))
        edge_y_weight = 0.85 if cy_n < 0.12 else 1.0
        rank_score = area_n * score * center_weight * edge_y_weight
        entry = (cx_n, eye_y_n, w_n, rank_score, score)
        fallback.append(entry)
        if ignore_corner_pip and cx_n > 0.76 and cy_n > 0.55 and w_n < 0.16:
            continue
        candidates.append(entry)

    pool = candidates if candidates else fallback
    best = max(pool, key=lambda item: item[3])
    return (
        max(0.0, min(1.0, best[0])),
        max(0.0, min(1.0, best[1])),
        best[2],
        best[4],
    )


def _detect_primary_face(
    detector: cv2.FaceDetectorYN,
    frame_bgr: np.ndarray,
    det_w: int,
    det_h: int,
    ignore_corner_pip: bool,
) -> tuple[float, float, float, float] | None:
    """Return (center_x_norm, eye_y_norm, width_norm, score) for the dominant primary speaker."""
    resized = cv2.resize(frame_bgr, (det_w, det_h), interpolation=cv2.INTER_AREA)
    detector.setInputSize((det_w, det_h))
    _, raw = detector.detect(resized)
    return _select_primary_face(raw, det_w, det_h, ignore_corner_pip)


def detect_speaker_eyeline(
    video_path: str,
    sample_frames: int = 12,
    ignore_corner_pip: bool = True,
) -> dict[str, Any]:
    """Detect median primary speaker (anchor_x, anchor_y) eye-line coordinates cleanly ignoring corner PiP."""
    model_path = get_yunet_model_path()
    if not model_path.exists():
        raise FileNotFoundError(f"YuNet model not found: {model_path}")

    src = to_container_path(video_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")

    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video with OpenCV: {src}")

    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    iw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH) or 1920)
    ih = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT) or 1080)
    scale = min(1.0, 640.0 / max(iw, ih))
    det_w = max(64, round(iw * scale))
    det_h = max(64, round(ih * scale))

    detector = cv2.FaceDetectorYN.create(str(model_path), "", (det_w, det_h), 0.55, 0.3, 20)

    xs: list[float] = []
    ys: list[float] = []
    scores: list[float] = []

    try:
        indices = (
            [int(total_frames * (i + 0.5) / sample_frames) for i in range(max(1, sample_frames))]
            if total_frames > 0
            else [0]
        )
        for idx in indices:
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            hit = _detect_primary_face(detector, frame, det_w, det_h, ignore_corner_pip)
            if hit:
                xs.append(hit[0])
                ys.append(hit[1])
                scores.append(hit[3])
    finally:
        cap.release()

    if not xs:
        return {
            "detected": False,
            "anchor_x": 0.50,
            "anchor_y": 0.36,
            "face_samples": 0,
            "confidence": 0.0,
        }

    return {
        "detected": True,
        "anchor_x": round(float(statistics.median(xs)), 3),
        "anchor_y": round(float(statistics.median(ys)), 3),
        "face_samples": len(xs),
        "confidence": round(float(statistics.median(scores)), 3),
    }


def smart_reframe_vertical(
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
    """Track the active speaker with YuNet and reframe cleanly to 9:16/1:1/4:5 with cut-snap & wide-shot safety."""
    if analyze_only:
        eyeline = detect_speaker_eyeline(source_path, sample_frames=12, ignore_corner_pip=ignore_corner_pip)
        return {"analyze_only": True, **eyeline}

    if wide_shot_mode not in {"center", "blur_bg"}:
        raise ValueError(f"Unsupported wide_shot_mode {wide_shot_mode!r}; choose 'center' or 'blur_bg'")

    from app.tools.editor import _detect_video_encoder

    aspect_dims = {
        "9:16": (1080, 1920),
        "1:1": (1080, 1080),
        "4:5": (1080, 1350),
    }
    if target_aspect not in aspect_dims:
        raise ValueError(f"Unsupported target_aspect {target_aspect!r}; choose from {list(aspect_dims)}")
    tw, th = aspect_dims[target_aspect]

    model_path = get_yunet_model_path()
    if not model_path.exists():
        raise FileNotFoundError(f"YuNet model not found: {model_path}")

    src = to_container_path(source_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Source not found: {source_path}")
    out_file = to_container_path(out_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    meta = probe_video(str(src), detect_silences=False, detect_cuts=False)
    fps_raw = str(meta["video"]["fps_raw"] or "30/1")

    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        raise RuntimeError(f"Could not open video: {src}")

    iw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    ih = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    scale = min(1.0, 640.0 / max(iw, ih))
    det_w = max(64, round(iw * scale))
    det_h = max(64, round(ih * scale))
    detector = cv2.FaceDetectorYN.create(str(model_path), "", (det_w, det_h), 0.55, 0.3, 20)

    target_ratio = tw / float(th)
    src_ratio = iw / float(ih)
    if src_ratio >= target_ratio:
        crop_h = ih
        crop_w = max(2, min(iw, round(ih * target_ratio / 2) * 2))
    else:
        crop_w = iw
        crop_h = max(2, min(ih, round(iw / target_ratio / 2) * 2))

    # Pass 1: fast stride scan for smoothed speaker horizontal trajectory + scene cuts + wide-crowd shots
    stride = max(1, int(sample_stride))
    sampled_x: dict[int, float] = {}
    sampled_y: dict[int, float] = {}
    sampled_wide: dict[int, bool] = {}
    cut_frames: set[int] = set()
    prev_thumb: np.ndarray | None = None
    idx = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok or frame is None:
                break
            if idx % stride == 0:
                thumb = cv2.resize(frame, (160, 90), interpolation=cv2.INTER_AREA).astype(np.float32)
                if prev_thumb is not None:
                    diff = float(np.mean(np.abs(thumb - prev_thumb)))
                    if diff >= scene_cut_threshold:
                        cut_frames.add(idx)
                prev_thumb = thumb

                resized = cv2.resize(frame, (det_w, det_h), interpolation=cv2.INTER_AREA)
                detector.setInputSize((det_w, det_h))
                _, raw = detector.detect(resized)
                if _is_wide_crowd_shot(raw, det_w, det_h, ignore_corner_pip=ignore_corner_pip):
                    sampled_wide[idx] = True
                    sampled_x[idx] = iw * 0.50
                    sampled_y[idx] = ih * 0.36
                else:
                    sampled_wide[idx] = False
                    hit = _select_primary_face(raw, det_w, det_h, ignore_corner_pip)
                    if hit:
                        sampled_x[idx] = hit[0] * iw
                        sampled_y[idx] = hit[1] * ih
            idx += 1
    finally:
        cap.release()

    total_frames = idx
    if total_frames == 0:
        raise RuntimeError(f"Zero frames read from {src}")

    if sampled_x:
        known_idx = np.array(sorted(sampled_x.keys()), dtype=np.float64)
        known_x = np.array([sampled_x[i] for i in known_idx], dtype=np.float64)
        known_y = np.array([sampled_y[i] for i in known_idx], dtype=np.float64)
        all_idx = np.arange(total_frames, dtype=np.float64)
        raw_x = np.interp(all_idx, known_idx, known_x)
        raw_y = np.interp(all_idx, known_idx, known_y)
    else:
        raw_x = np.full(total_frames, iw * 0.5, dtype=np.float64)
        raw_y = np.full(total_frames, ih * 0.36, dtype=np.float64)

    wide_mask: list[bool] = [sampled_wide.get((f_i // stride) * stride, False) for f_i in range(total_frames)]

    # Apply cut-snap + deadzone + exponential smoothing to eliminate micro-jitter and post-cut pan lag
    smooth_x = float(raw_x[0])
    smooth_y = float(raw_y[0])
    dz_px = deadzone_frac * iw
    traj_x: list[int] = []
    traj_y: list[int] = []
    max_x0 = max(0, iw - crop_w)
    max_y0 = max(0, ih - crop_h)
    for f_i in range(total_frames):
        tx = float(raw_x[f_i])
        ty = float(raw_y[f_i])
        if f_i in cut_frames:
            smooth_x, smooth_y = tx, ty
        else:
            if abs(tx - smooth_x) > dz_px:
                smooth_x += smoothing * (tx - smooth_x)
            if abs(ty - smooth_y) > dz_px:
                smooth_y += smoothing * (ty - smooth_y)
        x0 = max(0, min(max_x0, round(smooth_x - crop_w * 0.5)))
        y0 = max(0, min(max_y0, round(smooth_y - crop_h * 0.38)))
        traj_x.append(x0)
        traj_y.append(y0)

    enc_args = _detect_video_encoder(encoder, crf=crf)
    ff_cmd = [
        "ffmpeg",
        "-y",
        "-hide_banner",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "bgr24",
        "-s",
        f"{tw}x{th}",
        "-r",
        fps_raw,
        "-i",
        "-",
        "-i",
        str(src),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0?",
        *enc_args,
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "copy",
        "-shortest",
        "-movflags",
        "+faststart",
        str(out_file),
    ]

    proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    cap2 = cv2.VideoCapture(str(src))
    try:
        for f_i in range(total_frames):
            ok, frame = cap2.read()
            if not ok or frame is None:
                break
            if wide_shot_mode == "blur_bg" and wide_mask[f_i] and src_ratio > target_ratio:
                out_frame = _render_blur_letterbox(frame, tw, th)
            else:
                x0, y0 = traj_x[f_i], traj_y[f_i]
                cropped = frame[y0 : y0 + crop_h, x0 : x0 + crop_w]
                out_frame = cv2.resize(cropped, (tw, th), interpolation=cv2.INTER_LANCZOS4)
            assert proc.stdin is not None
            proc.stdin.write(out_frame.tobytes())
    finally:
        cap2.release()
        if proc.stdin:
            proc.stdin.close()

    stderr_bytes = proc.stderr.read() if proc.stderr else b""
    rc = proc.wait()
    if rc != 0:
        raise RuntimeError(f"Smart reframe FFmpeg pipe failed:\n{stderr_bytes.decode('utf-8', errors='replace')[-1500:]}")

    return {
        "ok": True,
        "output": path_info(out_file),
        "faces_detected_frames": len(sampled_x),
        "scene_cuts_detected": len(cut_frames),
        "wide_shot_frames": sum(1 for w in wide_mask if w),
        "total_frames": total_frames,
        "median_anchor": {
            "x": round(float(np.median(raw_x) / iw), 3),
            "y": round(float(np.median(raw_y) / ih), 3),
        },
        "probe": probe_video(str(out_file), detect_silences=False, detect_cuts=False),
    }
