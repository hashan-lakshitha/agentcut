"""Unit tests for v2 Video Agent tools: paths, FM captions + karaoke, Unicode Indic, presets, OTIO, and doctor."""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from pathlib import Path

import numpy as np

from app.paths import to_container_path, to_host_path
from app.tools.captions import build_fm_captions, build_unicode_captions, unicode_to_fmrashmee
from app.tools.editor import join_talking_head
from app.tools.highlights import compute_audio_energy_profile, extract_clips, merge_heatmap_peaks, score_highlight_windows
from app.tools.jobs import get_job_status, start_background_job
from app.tools.nle_export import export_otio_timeline
from app.tools.quality import run_doctor
from app.tools.smart_reframe import _is_wide_crowd_shot, _select_primary_face
from app.tools.transcribe import SINHASPEECH_CT2_DIR, resolve_whisper_model
from app.tools.tts import resolve_voice_id


def test_path_mapping_roundtrip() -> None:
    c_vid = to_container_path(r"D:\video\fb_reel_1034339469227105\source.mp4", force_container=True)
    assert c_vid == Path("/data/video/fb_reel_1034339469227105/source.mp4")
    assert to_host_path(c_vid) == r"D:\video\fb_reel_1034339469227105\source.mp4"

    c_dl = to_container_path(r"C:\Users\r123t\Downloads\WhatsApp Video.mp4", force_container=True)
    assert c_dl == Path("/data/downloads/WhatsApp Video.mp4")
    assert to_host_path(c_dl) == r"C:\Users\r123t\Downloads\WhatsApp Video.mp4"


def test_fmrashmee_verified_mappings() -> None:
    assert unicode_to_fmrashmee("රැ") == "r="
    assert unicode_to_fmrashmee("රු") == "re"
    assert unicode_to_fmrashmee("සුරැකුම්") == "iqr=l=\xef"
    assert "\xbe" in unicode_to_fmrashmee("ධාර්මිකව")
    assert "\xcb" in unicode_to_fmrashmee("විපක්ෂ")
    assert "\xd5" in unicode_to_fmrashmee("මඟතොට")
    assert "l%shd;aul" == unicode_to_fmrashmee("ක්‍රියාත්මක")
    assert "uka;%Sjre" == unicode_to_fmrashmee("මන්ත්‍රීවරු")


def test_build_fm_captions_phrase_and_proof(tmp_path: Path) -> None:
    ass_out = tmp_path / "captions_fm.ass"
    proof_out = tmp_path / "fm_proof.png"
    res = build_fm_captions(
        events=[
            {"start": 0.2, "end": 2.5, "style": "Badge", "text": "<<TAG:{\\c&H004FD5FF&}>><<EN:Clean Sri Lanka>>\nසැබෑ අරමුණ කුමක්ද?"},
            {"start": 0.4, "end": 3.0, "style": "Highlight", "text": "<<EN:Clean Sri Lanka>> සුරැකුම් මඟතොට\nක්‍රියාත්මක වැඩසටහන"},
        ],
        out_ass=str(ass_out),
        proof_png=str(proof_out),
        preset="broadcast_16_9",
    )
    assert ass_out.exists()
    assert proof_out.exists() and proof_out.stat().st_size > 1000
    body = ass_out.read_text(encoding="utf-8")
    assert "Clean Sri Lanka" in body
    assert f"Style: Main,{res['fm_font_family']}" in body
    assert res["margin_v"] == 78
    for ch in body:
        assert not ("\u0d80" <= ch <= "\u0dff")
    assert res["event_count"] == 2
    assert res["mode"] == "phrase"


def test_smart_font_selection_and_mobile_safe_margin(tmp_path: Path) -> None:
    from app.tools.captions import list_fonts, recommend_font_for_style

    fl = list_fonts()
    assert "recommendations" in fl
    assert "viral_reel" in fl["recommendations"]
    rec_pol = recommend_font_for_style("political_speech")
    assert rec_pol["sinhala_fm_file"] in {"FMBasuru x.ttf", "FMGanganee x.ttf", "FMRashmee x.ttf"}

    ass_si = tmp_path / "reel_si.ass"
    res_si = build_fm_captions(
        events=[{"start": 0.0, "end": 2.0, "style": "Highlight", "text": "<<EN:94,000>>න් <<EN:30>>න් <<EN:1>>ද?"}],
        out_ass=str(ass_si),
        proof_png="",
        width=1080,
        height=1920,
        preset="reel_9_16",
        video_style="political_speech",
        margin_v=430,
    )
    assert res_si["margin_v"] == 430
    assert ",430,1" in ass_si.read_text(encoding="utf-8")

    ass_en = tmp_path / "reel_en.ass"
    res_en = build_unicode_captions(
        events=[{"start": 0.0, "end": 2.0, "style": "Highlight", "text": "1/30th of 94,000!"}],
        out_ass=str(ass_en),
        language="en",
        width=1080,
        height=1920,
        preset="reel_9_16",
        video_style="english_reel",
    )
    assert res_en["margin_v"] == 420
    assert res_en["language"] == "en"


def test_build_fm_captions_karaoke_and_en(tmp_path: Path) -> None:
    ass_out = tmp_path / "karaoke_fm.ass"
    res = build_fm_captions(
        events=[
            {"start": 0.0, "end": 2.5, "style": "Main", "text": "<<EN:Clean Sri Lanka>> සුරැකුම් මඟතොට"},
        ],
        out_ass=str(ass_out),
        proof_png="",
        mode="karaoke",
    )
    assert res["mode"] == "karaoke"
    assert res["event_count"] == 5  # Clean, Sri, Lanka, සුරැකුම්, මඟතොට
    txt = ass_out.read_text(encoding="utf-8")
    assert r"{\c&H004FD5FF&}" in txt
    assert "Clean" in txt and "iqr=l=" in txt
    for ch in txt:
        assert not ("\u0d80" <= ch <= "\u0dff")


def test_build_unicode_captions_spacing_zero_and_karaoke(tmp_path: Path) -> None:
    for lang in ("si", "ta"):
        out = tmp_path / f"caps_{lang}.ass"
        sample = "සිංහල පරීක්ෂණ වචන" if lang == "si" else "தமிழ் சோதனை சொற்கள்"
        res = build_unicode_captions(
            events=[{"start": 0.1, "end": 2.1, "style": "Main", "text": sample}],
            out_ass=str(out),
            language=lang,
            mode="karaoke",
        )
        assert res["spacing"] == 0
        assert res["mode"] == "karaoke"
        assert res["event_count"] == 3
        txt = out.read_text(encoding="utf-8")
        assert ",100,100,0,0," in txt
        assert r"{\c&H004FD5FF&}" in txt


def test_join_talking_head_dry_run(tmp_path: Path) -> None:
    dummy = tmp_path / "clip.mp4"
    dummy.write_bytes(b"00")
    cutlist = {
        "width": 1080,
        "height": 1920,
        "fps": "30/1",
        "segments": [
            {"source": str(dummy), "start": 1.0, "end": 3.0, "mode": "normal"},
            {"source": str(dummy), "start": 5.0, "end": 7.0, "mode": "punch_in", "scale": 1.14, "anchor_x": 0.5, "anchor_y": 0.36},
            {"source": str(dummy), "start": 10.0, "end": 12.0, "mode": "normal", "joint_before": "dip_white", "flash_frames": 4, "flash_opacity": 0.6},
        ],
    }
    res = join_talking_head(cutlist=cutlist, out_path=str(tmp_path / "out.mp4"), dry_run=True)
    assert res["dry_run"] is True
    assert res["expected_duration_s"] == 6.0
    assert res["joint_times"] == [2.0, 4.0]
    fc = res["filter_complex"]
    assert "crop=1080:1920:76:96" in fc
    assert "color=c=white" in fc
    assert "afade=t=in:st=0:d=0.0300" in fc


def test_otio_export_roundtrip(tmp_path: Path) -> None:
    src = tmp_path / "source.mp4"
    broll = tmp_path / "broll.mp4"
    src.write_bytes(b"0")
    broll.write_bytes(b"0")
    otio_out = tmp_path / "timeline.otio"
    cutlist = {
        "fps": "30/1",
        "segments": [
            {"source": str(src), "start": 0.0, "end": 2.5, "mode": "normal"},
            {"source": str(src), "start": 4.0, "end": 6.0, "mode": "punch_in", "scale": 1.14},
        ],
        "broll_overlays": [
            {"source": str(broll), "source_start": 0.5, "duration": 1.5, "start_in_output": 2.0},
        ],
    }
    res = export_otio_timeline(cutlist=cutlist, out_otio=str(otio_out), timeline_name="TestEdit")
    assert res["ok"] is True
    assert otio_out.exists()
    assert res["tracks"] == ["V1", "V2_Broll", "A1"]
    assert res["clip_count"] == 2
    assert res["broll_count"] == 1


def test_model_and_voice_presets() -> None:
    if (SINHASPEECH_CT2_DIR / "model.bin").exists():
        assert resolve_whisper_model("sinhala_best") == str(SINHASPEECH_CT2_DIR)
    else:
        assert resolve_whisper_model("sinhala_best") == "itsskofficial/livewhisper-si-large-v3"
    assert resolve_whisper_model("sinhala_large") == "itsskofficial/livewhisper-si-large-v3"
    assert resolve_whisper_model("tamil_best") == "large-v3-turbo"
    assert resolve_voice_id("si_female") == "si-LK-ThiliniNeural"
    assert resolve_voice_id("si_male") == "si-LK-SameeraNeural"
    assert resolve_voice_id("ta_female") == "ta-LK-SaranyaNeural"
    assert resolve_voice_id("ta_male") == "ta-LK-KumarNeural"


def test_doctor_v3_capabilities() -> None:
    doc = run_doctor()
    assert doc["version"] == "2.0.0"
    assert doc["native_qc_ready"] is True
    assert doc["ffmpeg"]["libass"] is True
    assert doc["ai_capabilities"]["motion_templates_count"] >= 6
    assert doc["ai_capabilities"]["luts_count"] >= 4
    if Path("/.dockerenv").exists():
        assert doc["ffmpeg"]["libharfbuzz"] is True
        assert doc["ai_capabilities"]["deep_filter_ready"] is True
        assert doc["ai_capabilities"]["yunet_model_ready"] is True
        assert doc["ai_capabilities"]["silero_vad_ready"] is True
        assert doc["ai_capabilities"]["sinhaspeech_ct2_ready"] is True
        assert doc["ai_capabilities"]["batched_whisper_ready"] is True
        assert doc["ai_capabilities"]["html_motion_engine_ready"] is True


def test_native_qc_without_kinocut(tmp_path: Path) -> None:
    if not shutil.which("ffmpeg"):
        return
    from app.tools.quality import check_video_quality

    src = tmp_path / "qc_sample.mp4"
    gen = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc2=size=1280x720:rate=25:duration=2.0",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=440:duration=2.0",
            "-af",
            "loudnorm=I=-14:TP=-1.5:LRA=8",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(src),
        ],
        capture_output=True,
    )
    assert gen.returncode == 0
    qc = check_video_quality(str(src))
    assert qc["engine"] == "native_ffmpeg_opencv"
    assert qc["overall_score"] >= 70.0
    assert qc["av_sync"]["av_diff_s"] is not None
    assert qc["av_sync"]["av_diff_s"] <= 0.15


def test_auto_wrap_english_tokens() -> None:
    from app.tools.copilot import auto_wrap_english_tokens

    wrapped = auto_wrap_english_tokens("Clean Sri Lanka 2025: වැඩසටහන IMF සහ COPE වාර්තාව (100%)")
    assert "<<EN:Clean Sri Lanka 2025:>>" in wrapped
    assert "<<EN:IMF>>" in wrapped
    assert "<<EN:COPE>>" in wrapped
    assert "වැඩසටහන" in wrapped
    # Already wrapped tokens should not double-wrap
    assert auto_wrap_english_tokens(wrapped) == wrapped


def test_unified_studio_api_and_db(tmp_path: Path, monkeypatch) -> None:
    from fastapi.testclient import TestClient
    from app.server import create_app

    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path / "_studio"))
    monkeypatch.setenv("STUDIO_VIDEO_ROOT", str(tmp_path / "videos"))
    monkeypatch.delenv("STUDIO_PASSWORD", raising=False)

    client = TestClient(create_app())
    r_health = client.get("/health")
    assert r_health.status_code == 200
    body = r_health.json()
    assert body["status"] == "ok"
    assert body["version"] == "2.1.0"
    assert body["tools"] == 38
    assert body["mcp"] is True
    assert body["native_qc"] is True

    r_wrap = client.post("/api/captions/auto-wrap", json={"events": [{"start": 0, "end": 2, "text": "IMF 2025 සිංහල"}]})
    assert r_wrap.status_code == 200
    assert "<<EN:IMF 2025>>" in r_wrap.json()["events"][0]["text"]

    r_set = client.put("/api/settings", json={"ai_provider": "gemini", "ai_model": "gemini-2.5-flash"})
    assert r_set.status_code == 200
    assert r_set.json()["settings"]["ai_provider"] == "gemini"

    r_proj = client.get("/api/projects")
    assert r_proj.status_code == 200
    assert r_proj.json()["ok"] is True


def test_sinhaspeech_preset_and_baked_model() -> None:
    if (SINHASPEECH_CT2_DIR / "model.bin").exists():
        assert resolve_whisper_model("sinhala_best") == str(SINHASPEECH_CT2_DIR)
        assert (SINHASPEECH_CT2_DIR / "tokenizer.json").exists()
        assert (SINHASPEECH_CT2_DIR / "preprocessor_config.json").exists()
    assert resolve_whisper_model("sinhala_large") == "itsskofficial/livewhisper-si-large-v3"


def test_audio_energy_profile_and_highlight_scoring() -> None:
    sr = 16000
    t = np.linspace(0, 90, sr * 90, endpoint=False, dtype=np.float32)
    # Quiet background baseline + passionate loud burst between 45s and 75s
    wave = 0.02 * np.sin(2 * np.pi * 180 * t)
    burst = 0.45 * np.sin(2 * np.pi * 240 * t[sr * 45 : sr * 75])
    wave[sr * 45 : sr * 75] += burst
    # Desk-thump transient at t=58s
    wave[sr * 58 : sr * 58 + 2000] += 0.35

    profile = compute_audio_energy_profile(wave, sr=sr)
    assert profile["duration_s"] == 90.0
    assert len(profile["per_second_energy"]) == 90

    segs = [
        {"start": 2.0, "end": 18.0, "text": "intro words here", "words": [{"word": "a"}] * 6},
        {"start": 44.0, "end": 62.0, "text": "strong parliament challenge statement here", "words": [{"word": "w"}] * 38},
        {"start": 62.0, "end": 78.0, "text": "powerful conclusion with data and budget numbers", "words": [{"word": "w"}] * 32},
    ]
    heatmap_bins = [
        {"start": 45.0, "end": 65.0, "value": 0.92},
        {"start": 5.0, "end": 20.0, "value": 0.15},
    ]
    peaks = merge_heatmap_peaks(heatmap_bins, duration_s=90.0, threshold=0.65)
    assert len(peaks) == 1
    assert peaks[0]["peak_score"] == 0.92

    cands = score_highlight_windows(
        duration_s=90.0,
        segments=segs,
        energy_profile=profile,
        heatmap_bins=heatmap_bins,
        window_s=32.0,
        step_s=10.0,
        top_k=3,
        min_gap_s=20.0,
    )
    assert len(cands) >= 1
    top = cands[0]
    assert 36.0 <= top["start"] <= 55.0
    assert top["score"] > 50.0


def test_smart_reframe_wide_shot_detection() -> None:
    def _row(cx_n: float, cy_n: float, w_n: float, h_n: float, score: float) -> list[float]:
        dw, dh = 640.0, 360.0
        bw, bh = w_n * dw, h_n * dh
        bx, by = cx_n * dw - bw * 0.5, cy_n * dh - bh * 0.5
        return [bx, by, bw, bh] + [0.0] * 10 + [score]

    wide_crowd = [
        _row(0.32, 0.28, 0.026, 0.055, 0.85),
        _row(0.55, 0.30, 0.029, 0.060, 0.88),
        _row(0.88, 0.67, 0.030, 0.067, 0.91),
    ]
    assert _is_wide_crowd_shot(wide_crowd, 640, 360, ignore_corner_pip=True) is True

    active_speaker = [
        _row(0.54, 0.29, 0.075, 0.155, 0.91),
        _row(0.88, 0.67, 0.030, 0.067, 0.91),
    ]
    assert _is_wide_crowd_shot(active_speaker, 640, 360, ignore_corner_pip=True) is False


def test_background_job_engine_lifecycle(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("VIDEO_AGENT_JOBS_DIR", str(tmp_path / "jobs"))
    bad_file = tmp_path / "missing_video.mp4"
    started = start_background_job("video_transcribe", {"video_path": str(bad_file), "out_dir": str(tmp_path)})
    assert started["ok"] is True
    assert started["status"] == "running"
    jid = started["job_id"]

    deadline = time.monotonic() + 5.0
    status = get_job_status(jid)
    while status["status"] == "running" and time.monotonic() < deadline:
        time.sleep(0.05)
        status = get_job_status(jid)
    assert status["status"] == "failed"
    assert status["error"]

    listing = get_job_status()
    assert any(j["job_id"] == jid for j in listing["jobs"])


def test_extract_clips_lossless_and_mp3(tmp_path: Path) -> None:
    if not shutil.which("ffmpeg"):
        return
    src = tmp_path / "sample.mp4"
    gen = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "testsrc=size=320x240:rate=15:duration=2.0",
            "-f",
            "lavfi",
            "-i",
            "sine=frequency=520:duration=2.0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(src),
        ],
        capture_output=True,
    )
    assert gen.returncode == 0
    res = extract_clips(
        source_path=str(src),
        clips=[{"name": "hilite_one", "start": 0.2, "end": 1.4}],
        out_dir=str(tmp_path / "cuts"),
        accurate_trim=True,
        extract_audio_mp3=True,
        auto_polish_vertical=False,
    )
    assert res["ok"] is True
    assert res["clip_count"] == 1
    out_mp4 = tmp_path / "cuts" / "hilite_one.mp4"
    out_mp3 = tmp_path / "cuts" / "hilite_one.mp3"
    assert out_mp4.exists() and out_mp4.stat().st_size > 1000
    assert out_mp3.exists() and out_mp3.stat().st_size > 500


def test_primary_face_selection_composition() -> None:
    def _row(cx_n: float, cy_n: float, w_n: float, h_n: float, score: float) -> list[float]:
        dw, dh = 640.0, 360.0
        bw, bh = w_n * dw, h_n * dh
        bx, by = cx_n * dw - bw * 0.5, cy_n * dh - bh * 0.5
        return [bx, by, bw, bh] + [0.0] * 10 + [score]

    rows = [
        _row(0.54, 0.29, 0.075, 0.155, 0.906),   # center active speaker
        _row(0.14, 0.58, 0.080, 0.190, 0.904),   # slightly larger edge bystander
        _row(0.26, 0.09, 0.071, 0.152, 0.914),   # top-edge background figure
        _row(0.88, 0.67, 0.030, 0.067, 0.910),   # corner PiP interpreter
    ]
    picked = _select_primary_face(rows, 640, 360, ignore_corner_pip=True)
    assert picked is not None
    assert 0.50 <= picked[0] <= 0.58

    # Off-center close-up speaker should still beat a tiny background face near the center
    closeup_rows = [
        _row(0.22, 0.38, 0.18, 0.34, 0.92),
        _row(0.50, 0.35, 0.03, 0.07, 0.95),
    ]
    picked_closeup = _select_primary_face(closeup_rows, 640, 360, ignore_corner_pip=True)
    assert picked_closeup is not None
    assert 0.20 <= picked_closeup[0] <= 0.25


def test_v2_workspace_versions_brandkit_tweaks_and_notes(tmp_path: Path) -> None:
    from app.tools.workspace import (
        add_frame_note,
        get_brandkit,
        list_frame_notes,
        load_tweaks,
        manage_project_versions,
        resolve_frame_note,
        save_brandkit,
        save_tweaks,
    )

    pdir = tmp_path / "demo_proj"
    pdir.mkdir()

    bk = save_brandkit(pdir, {"channel_name": "Lanka News Desk", "colors": {"primary": "#FF9900"}})
    assert bk["channel_name"] == "Lanka News Desk"
    assert bk["colors"]["primary"] == "#FF9900"
    assert get_brandkit(pdir)["colors"]["accent"] == "#38BDF8"

    tw = save_tweaks(pdir, "ov_01", {"title": {"dx": 24, "dy": -12, "text": "සිංහල ටෙස්ට්"}})
    assert tw["overlays"]["ov_01"]["title"]["dx"] == 24
    assert load_tweaks(pdir)["overlays"]["ov_01"]["title"]["text"] == "සිංහල ටෙස්ට්"

    # Snapshot v001, mutate brandkit, snapshot v002, then restore v001 -> creates v003 cleanly
    s1 = manage_project_versions(pdir, action="snapshot", label="Initial setup")
    assert s1["version_id"] == "v001"
    save_brandkit(pdir, {"channel_name": "Changed Name"})
    s2 = manage_project_versions(pdir, action="snapshot", label="After rename")
    assert s2["version_id"] == "v002"
    r3 = manage_project_versions(pdir, action="restore", version_id="v001")
    assert r3["version_id"] == "v003"
    assert get_brandkit(pdir)["channel_name"] == "Lanka News Desk"
    assert manage_project_versions(pdir, action="list")["count"] == 3

    # Create sample video and verify visual frame note + close-up crop JPG extraction
    vid = pdir / "source.mp4"
    if shutil.which("ffmpeg"):
        subprocess.run(
            [
                "ffmpeg", "-y", "-f", "lavfi", "-i", "testsrc2=size=640x360:rate=15:duration=2.0",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(vid),
            ],
            capture_output=True,
            check=True,
        )
    added = add_frame_note(pdir, timestamp_s=0.8, note="Fix badge alignment", bbox=[0.1, 0.2, 0.3, 0.25], video_path=str(vid))
    nid = added["note"]["id"]
    assert added["note"]["status"] == "open"
    if vid.exists():
        assert (pdir / added["note"]["frame_rel_path"]).exists()
        assert (pdir / added["note"]["crop_rel_path"]).exists()

    assert list_frame_notes(pdir, status="open")["open_count"] == 1
    res = resolve_frame_note(pdir, nid, resolution="Adjusted dx=-12 in tweaks.json")
    assert res["note"]["status"] == "resolved"
    assert list_frame_notes(pdir, status="open")["open_count"] == 0


def test_v2_transcript_textcut_and_retake_detection(tmp_path: Path) -> None:
    from app.tools.textcut import build_cutlist_from_transcript, build_transcript_document

    transcript = {
        "language": "si",
        "model": "sinhala_best",
        "segments": [
            {
                "start": 0.0,
                "end": 6.5,
                "text": "අපි අද අපි අද කතා කරන්නේ අයවැය ගැන",
                "words": [
                    {"word": "අපි", "start": 0.1, "end": 0.4},
                    {"word": "අද", "start": 0.45, "end": 0.7},
                    {"word": "අපි", "start": 1.6, "end": 1.9},
                    {"word": "අද", "start": 1.95, "end": 2.2},
                    {"word": "කතා", "start": 2.3, "end": 2.7},
                    {"word": "කරන්නේ", "start": 2.75, "end": 3.2},
                    {"word": "අයවැය", "start": 4.4, "end": 4.9},
                    {"word": "ගැන", "start": 5.0, "end": 5.4},
                ],
            }
        ],
    }
    doc = build_transcript_document(transcript, min_pause_s=0.5)
    assert doc["word_count"] == 8
    assert doc["pause_count"] == 2
    assert 0 in doc["retake_word_ids"] and 1 in doc["retake_word_ids"]

    dummy = tmp_path / "talk.mp4"
    dummy.write_bytes(b"00")
    cut = build_cutlist_from_transcript(
        source_path=str(dummy),
        words=doc["words"],
        deleted_word_ids=doc["retake_word_ids"],
        trim_pauses_over_s=0.8,
        out_cutlist_path=str(tmp_path / "cutlist.json"),
    )
    assert cut["ok"] is True
    assert cut["segment_count"] == 2  # split across the 1.2s pause before අයවැය
    assert cut["cutlist"]["segments"][1]["mode"] == "punch_in"
    assert (tmp_path / "cutlist.json").exists()


def test_v2_templates_luts_otio_markers_and_overlay_proof(tmp_path: Path) -> None:
    from app.tools.luts import build_color_filter_chain, list_luts
    from app.tools.motion_overlay import inject_runtime_into_html, playwright_available, render_html_overlay_proof
    from app.tools.templates import apply_motion_template, list_motion_templates

    tpls = list_motion_templates()
    assert tpls["count"] == 12
    pdir = tmp_path / "tpl_proj"
    pdir.mkdir()
    applied = apply_motion_template(
        pdir,
        "sl_news_lower_third",
        params={"title": "Clean Sri Lanka විශේෂ විවාදය", "badge": "LIVE"},
        start_s=1.0,
        duration_s=5.0,
    )
    assert applied["ok"] is True
    html_p = Path(applied["html_file"]["container_path"])
    assert html_p.exists()
    injected = inject_runtime_into_html(html_p.read_text(encoding="utf-8"), tweaks={"badge": {"text": "BREAKING"}})
    assert "window.filmHost" in injected and "BREAKING" in injected

    if playwright_available():
        proof_png = pdir / "proof.png"
        pr = render_html_overlay_proof(
            str(html_p),
            str(proof_png),
            t=1.5,
            width=1280,
            height=720,
            tweaks={"badge": {"text": "BREAKING"}},
        )
        assert pr["ok"] is True
        assert proof_png.exists() and proof_png.stat().st_size > 2000
        assert len(pr["elements"]) >= 3

    luts_info = list_luts()
    assert luts_info["count"] >= 4
    chain = build_color_filter_chain(lut_path="broadcast_clean.cube", exposure=0.05, contrast=1.1, warmth=0.04, vignette=0.2)
    assert chain is not None and "lut3d=" in chain and "eq=" in chain and "colorbalance=" in chain and "vignette=" in chain

    # Verify OTIO markers & overlay track roundtrip
    src = tmp_path / "src.mp4"
    src.write_bytes(b"0")
    otio_res = export_otio_timeline(
        cutlist={"fps": "30/1", "segments": [{"source": str(src), "start": 0.0, "end": 4.0, "mode": "normal"}]},
        out_otio=str(tmp_path / "v2.otio"),
        notes=[{"id": "n1", "timestamp_s": 1.5, "note": "Check Sinhala caption", "status": "open"}],
        overlays=[applied["overlay"]],
    )
    assert otio_res["marker_count"] == 1
    assert otio_res["overlay_count"] == 1
    assert "V3_Overlays" in otio_res["tracks"]
