"""Free Sinhala/Tamil/English neural voiceover synthesis with word-level timings via edge-tts."""

from __future__ import annotations

import asyncio
import json
import subprocess
from pathlib import Path
from typing import Any

from app.paths import path_info, to_container_path

VOICE_PRESETS: dict[str, str] = {
    "si_male": "si-LK-SameeraNeural",
    "si_female": "si-LK-ThiliniNeural",
    "ta_male": "ta-LK-KumarNeural",
    "ta_female": "ta-LK-SaranyaNeural",
    "en_male": "en-US-AndrewNeural",
    "en_female": "en-US-AriaNeural",
}


def resolve_voice_id(voice: str) -> str:
    """Resolve a short preset (si_female, ta_male, etc.) or pass through an edge-tts voice ID."""
    key = (voice or "si_female").strip()
    return VOICE_PRESETS.get(key.lower(), key)


async def _synth_async(
    text: str,
    voice_id: str,
    rate: str,
    pitch: str,
    out_file: Path,
) -> list[dict[str, Any]]:
    import edge_tts

    comm = edge_tts.Communicate(text=text, voice=voice_id, rate=rate, pitch=pitch)
    timings: list[dict[str, Any]] = []
    with out_file.open("wb") as fh:
        async for chunk in comm.stream():
            ctype = chunk.get("type")
            if ctype == "audio":
                fh.write(chunk["data"])
            elif ctype in {"WordBoundary", "SentenceBoundary"}:
                start_s = float(chunk.get("offset", 0)) / 10_000_000.0
                dur_s = float(chunk.get("duration", 0)) / 10_000_000.0
                timings.append(
                    {
                        "type": ctype,
                        "text": str(chunk.get("text", "")),
                        "start": round(start_s, 3),
                        "end": round(start_s + dur_s, 3),
                    }
                )
    return timings


async def generate_tts_async(
    text: str,
    out_mp3: str,
    voice: str = "si_female",
    rate: str = "+0%",
    pitch: str = "+0Hz",
    timings_json: str | None = None,
) -> dict[str, Any]:
    """Generate a natural neural voiceover MP3 and word/sentence timing metadata asynchronously via edge-tts."""
    if not text or not text.strip():
        raise ValueError("TTS text cannot be empty.")

    out_file = to_container_path(out_mp3)
    out_file.parent.mkdir(parents=True, exist_ok=True)
    voice_id = resolve_voice_id(voice)

    timings = await _synth_async(text=text, voice_id=voice_id, rate=rate, pitch=pitch, out_file=out_file)

    t_path = to_container_path(timings_json) if timings_json else out_file.with_suffix(".timings.json")
    t_path.parent.mkdir(parents=True, exist_ok=True)
    t_path.write_text(json.dumps({"voice": voice_id, "timings": timings}, ensure_ascii=False, indent=2), encoding="utf-8")

    ffp = await asyncio.to_thread(
        subprocess.run,
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=noprint_wrappers=1:nokey=1", str(out_file)],
        capture_output=True,
        text=True,
        encoding="utf-8",
    )
    dur = round(float(ffp.stdout.strip()), 3) if ffp.returncode == 0 and ffp.stdout.strip() else None

    return {
        "ok": True,
        "voice": voice_id,
        "audio": path_info(out_file),
        "timings_file": path_info(t_path),
        "duration_s": dur,
        "timing_count": len(timings),
        "timings_preview": timings[:12],
    }


def generate_tts(
    text: str,
    out_mp3: str,
    voice: str = "si_female",
    rate: str = "+0%",
    pitch: str = "+0Hz",
    timings_json: str | None = None,
) -> dict[str, Any]:
    """Synchronous wrapper for generate_tts_async safe inside or outside an active asyncio loop."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(
            generate_tts_async(text=text, out_mp3=out_mp3, voice=voice, rate=rate, pitch=pitch, timings_json=timings_json)
        )
    from concurrent.futures import ThreadPoolExecutor

    with ThreadPoolExecutor(max_workers=1) as pool:
        return pool.submit(
            lambda: asyncio.run(
                generate_tts_async(text=text, out_mp3=out_mp3, voice=voice, rate=rate, pitch=pitch, timings_json=timings_json)
            )
        ).result()
