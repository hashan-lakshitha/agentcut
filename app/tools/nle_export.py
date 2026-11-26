"""Export Video Agent cutlists into multi-track OpenTimelineIO (.otio) for DaVinci Resolve / NLE handoff."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import opentimelineio as otio

from app.paths import path_info, to_container_path, to_host_path


def _fps_float(fps_raw: str | int | float) -> float:
    if isinstance(fps_raw, (int, float)):
        return float(fps_raw)
    txt = str(fps_raw).strip()
    if "/" in txt:
        n, d = txt.split("/", 1)
        return float(n) / float(d)
    return float(txt)


def export_otio_timeline(
    cutlist: dict[str, Any] | str,
    out_otio: str,
    timeline_name: str = "VideoAgent_Edit",
    notes: list[dict[str, Any]] | None = None,
    overlays: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Generate and validate a multi-track .otio timeline (V1, V2 B-roll, V3 Overlays, Markers, A1) ready for DaVinci Resolve."""
    cfg = (
        json.loads(to_container_path(cutlist).read_text(encoding="utf-8"))
        if isinstance(cutlist, str)
        else dict(cutlist)
    )
    segments = cfg.get("segments") or []
    if not segments:
        raise ValueError("cutlist must contain at least one segment.")

    rate = _fps_float(cfg.get("fps") or 30.0)
    out_file = to_container_path(out_otio)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    tl = otio.schema.Timeline(name=timeline_name)
    v1 = otio.schema.Track(name="V1", kind=otio.schema.TrackKind.Video)
    a1 = otio.schema.Track(name="A1", kind=otio.schema.TrackKind.Audio)

    total_frames = 0
    for idx, seg in enumerate(segments, start=1):
        start_s = float(seg["start"])
        end_s = float(seg["end"])
        dur_s = max(0.04, end_s - start_s)
        src_c = to_container_path(str(seg["source"]))
        src_host = to_host_path(src_c)

        rt_start = otio.opentime.RationalTime(round(start_s * rate), rate)
        rt_dur = otio.opentime.RationalTime(max(1, round(dur_s * rate)), rate)
        rng = otio.opentime.TimeRange(start_time=rt_start, duration=rt_dur)
        ref = otio.schema.ExternalReference(target_url=src_host)
        meta = {
            "video_agent": {
                "mode": seg.get("mode", "normal"),
                "scale": seg.get("scale", 1.0),
                "anchor_x": seg.get("anchor_x", 0.50),
                "anchor_y": seg.get("anchor_y", 0.36),
                "joint_before": seg.get("joint_before", "none"),
            }
        }
        v_clip = otio.schema.Clip(name=f"Clip_{idx:02d}_{seg.get('mode', 'normal')}", media_reference=ref, source_range=rng, metadata=meta)
        a_clip = otio.schema.Clip(name=f"Audio_{idx:02d}", media_reference=otio.schema.ExternalReference(target_url=src_host), source_range=rng, metadata=meta)
        v1.append(v_clip)
        a1.append(a_clip)
        total_frames += rt_dur.value

    tl.tracks.append(v1)

    brolls = cfg.get("broll_overlays") or []
    if brolls:
        v2 = otio.schema.Track(name="V2_Broll", kind=otio.schema.TrackKind.Video)
        cursor_frames = 0
        for b_idx, br in enumerate(sorted(brolls, key=lambda x: float(x["start_in_output"])), start=1):
            st_frames = round(float(br["start_in_output"]) * rate)
            if st_frames > cursor_frames:
                gap_rng = otio.opentime.TimeRange(
                    start_time=otio.opentime.RationalTime(0, rate),
                    duration=otio.opentime.RationalTime(st_frames - cursor_frames, rate),
                )
                v2.append(otio.schema.Gap(source_range=gap_rng))
                cursor_frames = st_frames
            b_s = float(br.get("source_start", 0.0))
            b_d = float(br["duration"])
            d_frames = max(1, round(b_d * rate))
            b_ref = otio.schema.ExternalReference(target_url=to_host_path(to_container_path(str(br["source"]))))
            b_rng = otio.opentime.TimeRange(
                start_time=otio.opentime.RationalTime(round(b_s * rate), rate),
                duration=otio.opentime.RationalTime(d_frames, rate),
            )
            v2.append(otio.schema.Clip(name=f"BRoll_{b_idx:02d}", media_reference=b_ref, source_range=b_rng))
            cursor_frames += d_frames
        tl.tracks.append(v2)

    # Attach Frame Notes as DaVinci Resolve timeline markers on V1
    marker_count = 0
    for note in (notes or []):
        ts = float(note.get("timestamp_s", 0.0))
        color = otio.schema.MarkerColor.GREEN if note.get("status") == "resolved" else otio.schema.MarkerColor.RED
        mrng = otio.opentime.TimeRange(
            start_time=otio.opentime.RationalTime(round(ts * rate), rate),
            duration=otio.opentime.RationalTime(1, rate),
        )
        v1.markers.append(
            otio.schema.Marker(
                name=str(note.get("note", "Note"))[:64],
                marked_range=mrng,
                color=color,
                comment=str(note.get("resolution") or note.get("note") or ""),
                metadata={"video_agent_note_id": note.get("id")},
            )
        )
        marker_count += 1

    # Add optional HTML Motion Overlays track (V3_Overlays)
    ov_list = overlays or cfg.get("html_overlays") or []
    if ov_list:
        v3 = otio.schema.Track(name="V3_Overlays", kind=otio.schema.TrackKind.Video)
        cursor_f = 0
        for ov_idx, ov in enumerate(sorted(ov_list, key=lambda x: float(x.get("start_s", 0.0))), start=1):
            st_f = round(float(ov.get("start_s", 0.0)) * rate)
            if st_f > cursor_f:
                v3.append(
                    otio.schema.Gap(
                        source_range=otio.opentime.TimeRange(
                            start_time=otio.opentime.RationalTime(0, rate),
                            duration=otio.opentime.RationalTime(st_f - cursor_f, rate),
                        )
                    )
                )
                cursor_f = st_f
            d_f = max(1, round(float(ov.get("duration_s", 3.0)) * rate))
            ov_target = str(ov.get("rendered_path") or ov.get("html_rel") or f"overlay_{ov_idx}.html")
            v3.append(
                otio.schema.Clip(
                    name=str(ov.get("label") or f"Overlay_{ov_idx:02d}"),
                    media_reference=otio.schema.ExternalReference(target_url=ov_target),
                    source_range=otio.opentime.TimeRange(
                        start_time=otio.opentime.RationalTime(0, rate),
                        duration=otio.opentime.RationalTime(d_f, rate),
                    ),
                    metadata={"video_agent_overlay": ov},
                )
            )
            cursor_f += d_f
        tl.tracks.append(v3)

    tl.tracks.append(a1)
    otio.adapters.write_to_file(tl, str(out_file))

    # Validate roundtrip readability
    loaded = otio.adapters.read_from_file(str(out_file))
    return {
        "ok": True,
        "otio_file": path_info(out_file),
        "timeline_name": loaded.name,
        "tracks": [t.name for t in loaded.tracks],
        "clip_count": len(segments),
        "broll_count": len(brolls),
        "overlay_count": len(ov_list),
        "marker_count": marker_count,
        "fps": rate,
    }
