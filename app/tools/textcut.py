"""Transcript-based 'Cut by Editing Text' engine (Linnea-inspired): word selection, pause chips, retake detection & talking-head cutlist builder."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from app.paths import path_info, to_container_path


def _norm_token(word: str) -> str:
    return re.sub(r"[^\w\u0D80-\u0DFF\u0B80-\u0BFF]+", "", (word or "").strip().lower())


def build_transcript_document(
    transcript_data: dict[str, Any],
    *,
    min_pause_s: float = 0.45,
    deleted_word_ids: list[int] | None = None,
) -> dict[str, Any]:
    """Flatten faster-whisper / SinhaSpeech JSON into an editable word stream with pause chips and retake hints."""
    segments = transcript_data.get("segments") or []
    deleted_set = {int(i) for i in (deleted_word_ids or [])}
    words_out: list[dict[str, Any]] = []
    wid = 0

    for seg_idx, seg in enumerate(segments):
        seg_start = float(seg.get("start", 0.0))
        seg_end = float(seg.get("end", seg_start))
        seg_words = seg.get("words") or []
        if seg_words:
            for w in seg_words:
                txt = str(w.get("word", "")).strip()
                if not txt:
                    continue
                ws = float(w.get("start", seg_start))
                we = max(ws + 0.03, float(w.get("end", ws + 0.12)))
                words_out.append(
                    {
                        "id": wid,
                        "seg_idx": seg_idx,
                        "word": txt,
                        "start": round(ws, 3),
                        "end": round(we, 3),
                        "deleted": wid in deleted_set,
                        "retake_candidate": False,
                    }
                )
                wid += 1
        else:
            # Synthesize proportional word timings if segment lacked word timestamps
            tokens = [t for t in str(seg.get("text", "")).strip().split() if t]
            if not tokens:
                continue
            span = max(0.1, seg_end - seg_start)
            total_chars = max(1, sum(len(t) for t in tokens))
            cursor = seg_start
            for tok in tokens:
                dur = span * (len(tok) / total_chars)
                we = min(seg_end, cursor + max(0.04, dur))
                words_out.append(
                    {
                        "id": wid,
                        "seg_idx": seg_idx,
                        "word": tok,
                        "start": round(cursor, 3),
                        "end": round(max(cursor + 0.03, we), 3),
                        "deleted": wid in deleted_set,
                        "retake_candidate": False,
                    }
                )
                cursor = we
                wid += 1

    # Detect consecutive repeated starts / retakes (2-3 word matching prefix within 8 seconds)
    retake_word_ids: list[int] = []
    n_words = len(words_out)
    for i in range(n_words - 4):
        p1 = [_norm_token(words_out[i + k]["word"]) for k in range(2)]
        if not all(p1):
            continue
        for j in range(i + 2, min(n_words - 1, i + 14)):
            if words_out[j]["start"] - words_out[i]["start"] > 8.0:
                break
            p2 = [_norm_token(words_out[j + k]["word"]) for k in range(2)]
            if p1 == p2:
                # Mark earlier false start [i .. j-1] as retake candidate (keeping the later fluent take)
                for r in range(i, j):
                    words_out[r]["retake_candidate"] = True
                    retake_word_ids.append(r)
                break

    # Compute inter-word pause chips
    pauses: list[dict[str, Any]] = []
    for idx in range(len(words_out) - 1):
        gap = round(words_out[idx + 1]["start"] - words_out[idx]["end"], 3)
        if gap >= min_pause_s:
            pauses.append(
                {
                    "after_word_id": words_out[idx]["id"],
                    "start": words_out[idx]["end"],
                    "end": words_out[idx + 1]["start"],
                    "duration_s": gap,
                }
            )

    total_dur = words_out[-1]["end"] if words_out else 0.0
    return {
        "ok": True,
        "language": transcript_data.get("language"),
        "model": transcript_data.get("model"),
        "word_count": len(words_out),
        "pause_count": len(pauses),
        "retake_word_ids": sorted(set(retake_word_ids)),
        "duration_s": round(total_dur, 3),
        "words": words_out,
        "pauses": pauses,
    }


def build_cutlist_from_transcript(
    source_path: str,
    words: list[dict[str, Any]],
    *,
    deleted_word_ids: list[int] | None = None,
    trim_pauses_over_s: float | None = None,
    pad_before_s: float = 0.06,
    pad_after_s: float = 0.09,
    merge_gap_s: float = 0.20,
    alternate_punch_in: bool = True,
    punch_in_scale: float = 1.13,
    anchor_x: float = 0.50,
    anchor_y: float = 0.36,
    width: int | None = None,
    height: int | None = None,
    fps: str | float | None = None,
    out_cutlist_path: str | None = None,
) -> dict[str, Any]:
    """Convert editable transcript words (with deleted IDs & pause limit) into a zero-drift talking-head cutlist."""
    src = to_container_path(source_path).resolve()
    deleted_set = {int(i) for i in (deleted_word_ids or [])}
    kept_words = [
        w for w in words if int(w.get("id", -1)) not in deleted_set and not bool(w.get("deleted", False))
    ]
    if not kept_words:
        raise ValueError("Cannot build cutlist: all words were deleted.")

    kept_words.sort(key=lambda w: float(w["start"]))

    # Group contiguous kept words into intervals; split when words were deleted between them
    # OR when an inter-word pause exceeds trim_pauses_over_s.
    raw_spans: list[list[float]] = []
    cur_start = max(0.0, float(kept_words[0]["start"]) - pad_before_s)
    cur_end = float(kept_words[0]["end"]) + pad_after_s
    prev_id = int(kept_words[0].get("id", 0))
    prev_raw_end = float(kept_words[0]["end"])

    for w in kept_words[1:]:
        wid = int(w.get("id", prev_id + 1))
        ws = float(w["start"])
        we = float(w["end"])
        raw_gap = ws - prev_raw_end
        had_deleted_between = wid > prev_id + 1
        pause_too_long = trim_pauses_over_s is not None and raw_gap > float(trim_pauses_over_s)

        if had_deleted_between or pause_too_long:
            # Close current segment and start a fresh one
            raw_spans.append([cur_start, cur_end])
            cur_start = max(0.0, ws - pad_before_s)
            cur_end = we + pad_after_s
        else:
            cur_end = max(cur_end, we + pad_after_s)
        prev_id = wid
        prev_raw_end = we

    raw_spans.append([cur_start, cur_end])

    # Merge tiny overlapping or sub-merge_gap spans so we never create microscopic jump cuts
    merged: list[list[float]] = []
    for st, en in raw_spans:
        if en - st < 0.08:
            continue
        if merged and st <= merged[-1][1] + merge_gap_s:
            merged[-1][1] = max(merged[-1][1], en)
        else:
            merged.append([round(st, 3), round(en, 3)])

    if not merged:
        raise ValueError("No valid segments remained after merging.")

    segments: list[dict[str, Any]] = []
    kept_dur = 0.0
    for idx, (st, en) in enumerate(merged):
        mode = "punch_in" if (alternate_punch_in and idx % 2 == 1) else "normal"
        seg: dict[str, Any] = {
            "source": str(src),
            "start": round(st, 3),
            "end": round(en, 3),
            "mode": mode,
            "anchor_x": round(float(anchor_x), 3),
            "anchor_y": round(float(anchor_y), 3),
        }
        if mode == "punch_in":
            seg["scale"] = round(float(punch_in_scale), 3)
        segments.append(seg)
        kept_dur += max(0.0, en - st)

    orig_span = float(words[-1]["end"]) - float(words[0]["start"]) if words else kept_dur
    cutlist: dict[str, Any] = {
        "segments": segments,
        "normalize_lufs": -14.0,
        "presence_eq": True,
        "fade_ms": 30,
    }
    if width and height:
        cutlist["width"] = int(width)
        cutlist["height"] = int(height)
    if fps:
        cutlist["fps"] = fps

    out_info = None
    if out_cutlist_path:
        out_p = to_container_path(out_cutlist_path)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        out_p.write_text(json.dumps(cutlist, ensure_ascii=False, indent=2), encoding="utf-8")
        out_info = path_info(out_p)

    return {
        "ok": True,
        "segment_count": len(segments),
        "kept_words": len(kept_words),
        "deleted_words": len(words) - len(kept_words),
        "kept_duration_s": round(kept_dur, 2),
        "removed_duration_s": round(max(0.0, orig_span - kept_dur), 2),
        "cutlist": cutlist,
        "cutlist_file": out_info,
    }
