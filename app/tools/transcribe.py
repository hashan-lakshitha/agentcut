"""Offline word-level ASR transcription, SRT export, and phrase packing via faster-whisper."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from app.paths import path_info, to_container_path

SINHASPEECH_CT2_DIR = Path("/app/models/sinhaspeech-small-ct2")

MODEL_PRESETS: dict[str, str] = {
    "sinhala_best": str(SINHASPEECH_CT2_DIR),
    "sinhala_large": "itsskofficial/livewhisper-si-large-v3",
    "tamil_best": "large-v3-turbo",
    "turbo": "large-v3-turbo",
}


def resolve_whisper_model(model: str) -> str:
    """Resolve preset names like 'sinhala_best' or 'turbo' to concrete CTranslate2 model IDs or baked paths."""
    key = (model or "small").strip()
    low = key.lower()
    if low == "sinhala_best":
        if (SINHASPEECH_CT2_DIR / "model.bin").exists():
            return str(SINHASPEECH_CT2_DIR)
        return "itsskofficial/livewhisper-si-large-v3"
    return MODEL_PRESETS.get(low, key)


def _pick_device_and_compute(device: str) -> tuple[str, str]:
    req = (device or os.environ.get("WHISPER_DEVICE", "auto")).strip().lower()
    if req == "cpu":
        return "cpu", "int8"
    if req == "cuda":
        return "cuda", "float16"
    try:
        import ctranslate2

        if ctranslate2.get_cuda_device_count() > 0:
            return "cuda", "float16"
    except Exception:
        pass
    return "cpu", "int8"


def _fmt_srt_ts(sec: float) -> str:
    ms = max(0, round(float(sec) * 1000))
    h = ms // 3_600_000
    rem = ms % 3_600_000
    m = rem // 60_000
    rem %= 60_000
    s = rem // 1_000
    rem %= 1_000
    return f"{h:02d}:{m:02d}:{s:02d},{rem:03d}"


def _write_srt(segments: list[dict[str, Any]], srt_out: Path) -> None:
    blocks: list[str] = []
    for i, seg in enumerate(segments, start=1):
        blocks.append(f"{i}\n{_fmt_srt_ts(seg['start'])} --> {_fmt_srt_ts(seg['end'])}\n{seg['text'].strip()}\n")
    srt_out.write_text("\n".join(blocks), encoding="utf-8")


def _pack_phrases(segments: list[dict[str, Any]], gap_threshold: float = 0.5) -> str:
    """Pack word-level segments into readable phrase blocks broken on pauses >= 0.5s."""
    words: list[dict[str, Any]] = []
    for seg in segments:
        for w in seg.get("words") or []:
            txt = str(w.get("word", "")).strip()
            if txt:
                words.append({"start": float(w["start"]), "end": float(w["end"]), "text": txt})

    if not words:
        return "\n".join(f"  [{seg['start']:06.2f}-{seg['end']:06.2f}] {seg['text'].strip()}" for seg in segments)

    phrases: list[list[dict[str, Any]]] = [[words[0]]]
    for w in words[1:]:
        prev = phrases[-1][-1]
        if w["start"] - prev["end"] >= gap_threshold:
            phrases.append([w])
        else:
            phrases[-1].append(w)

    return "\n".join(
        f"  [{p[0]['start']:06.2f}-{p[-1]['end']:06.2f}] " + " ".join(x["text"] for x in p)
        for p in phrases
    )


def transcribe_video(
    video_path: str,
    out_dir: str,
    model: str = "small",
    language: str | None = None,
    device: str = "auto",
    batch_size: int = 16,
    use_batched: bool = True,
) -> dict[str, Any]:
    """Run local faster-whisper (with BatchedInferencePipeline GPU acceleration), cache JSON, and emit takes_packed.md + .srt."""
    from faster_whisper import BatchedInferencePipeline, WhisperModel
    from app.tools.ingest import decode_audio_16k

    t0 = time.perf_counter()
    src = to_container_path(video_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Video not found: {video_path}")

    dest = to_container_path(out_dir)
    transcripts_dir = dest / "transcripts"
    transcripts_dir.mkdir(parents=True, exist_ok=True)
    json_out = transcripts_dir / f"{src.stem}.json"
    packed_out = dest / "takes_packed.md"
    srt_out = dest / f"{src.stem}.srt"

    audio_16k = decode_audio_16k(src)
    resolved_model = resolve_whisper_model(model)
    chosen_device, compute_type = _pick_device_and_compute(device)

    def _collect(seg_iter: Any, info: Any, batched: bool) -> tuple[list[dict[str, Any]], str, float, bool]:
        parsed: list[dict[str, Any]] = []
        for seg in seg_iter:
            parsed.append(
                {
                    "id": seg.id,
                    "start": round(float(seg.start), 3),
                    "end": round(float(seg.end), 3),
                    "text": seg.text.strip(),
                    "words": [
                        {
                            "word": w.word,
                            "start": round(float(w.start), 3),
                            "end": round(float(w.end), 3),
                            "probability": round(float(w.probability), 3),
                        }
                        for w in (getattr(seg, "words", None) or [])
                    ],
                }
            )
        return parsed, str(getattr(info, "language", language or "unknown")), float(getattr(info, "language_probability", 1.0) or 1.0), batched

    def _run(dev: str, ctype: str) -> tuple[list[dict[str, Any]], str, float, bool]:
        wm = WhisperModel(resolved_model, device=dev, compute_type=ctype)
        lang_arg = language or None
        eff_batch = max(1, int(batch_size) if dev == "cuda" else min(4, int(batch_size)))
        if use_batched:
            bip = BatchedInferencePipeline(model=wm)
            try:
                seg_iter, info = bip.transcribe(
                    audio_16k,
                    word_timestamps=True,
                    language=lang_arg,
                    vad_filter=True,
                    batch_size=eff_batch,
                )
                return _collect(seg_iter, info, True)
            except Exception:
                try:
                    seg_iter, info = bip.transcribe(
                        audio_16k,
                        word_timestamps=False,
                        language=lang_arg,
                        vad_filter=True,
                        batch_size=eff_batch,
                    )
                    return _collect(seg_iter, info, True)
                except Exception:
                    pass
        try:
            seg_iter, info = wm.transcribe(
                audio_16k,
                word_timestamps=True,
                language=lang_arg,
                vad_filter=True,
            )
            return _collect(seg_iter, info, False)
        except Exception:
            seg_iter, info = wm.transcribe(
                audio_16k,
                word_timestamps=False,
                language=lang_arg,
                vad_filter=True,
            )
            return _collect(seg_iter, info, False)

    fallback_warning: str | None = None
    try:
        segs, det_lang, lang_prob, batched_used = _run(chosen_device, compute_type)
    except Exception as exc:
        if chosen_device != "cpu":
            fallback_warning = f"GPU execution on {chosen_device}/{compute_type} failed ({exc}); fell back to cpu/int8."
            chosen_device, compute_type = "cpu", "int8"
            segs, det_lang, lang_prob, batched_used = _run("cpu", "int8")
        else:
            raise

    elapsed_s = round(time.perf_counter() - t0, 2)
    payload = {
        "source": str(src),
        "model": resolved_model,
        "device": f"{chosen_device}/{compute_type}",
        "batched": batched_used,
        "batch_size": max(1, int(batch_size) if chosen_device == "cuda" else min(4, int(batch_size))),
        "elapsed_s": elapsed_s,
        "fallback_warning": fallback_warning,
        "language": det_lang,
        "language_probability": round(lang_prob, 3),
        "segments": segs,
    }
    json_out.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    packed_body = f"## {src.stem} ({det_lang}, {len(segs)} segments, model={resolved_model}, {payload['device']})\n" + _pack_phrases(segs) + "\n"
    packed_out.write_text(packed_body, encoding="utf-8")
    _write_srt(segs, srt_out)

    return {
        "source": path_info(src),
        "model": resolved_model,
        "device": payload["device"],
        "batched": batched_used,
        "elapsed_s": elapsed_s,
        "fallback_warning": fallback_warning,
        "language": det_lang,
        "language_probability": payload["language_probability"],
        "segment_count": len(segs),
        "transcript_json": path_info(json_out),
        "takes_packed_md": path_info(packed_out),
        "srt_file": path_info(srt_out),
        "preview": packed_body[:2500],
    }
