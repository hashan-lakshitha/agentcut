"""Full HTTP integration tests for modular app/routes/*, per-project locks, job cancel & Unified 1-Click Master Export."""

from __future__ import annotations

import shutil
import subprocess
import threading
from pathlib import Path

from fastapi.testclient import TestClient

from app.server import create_app


def _make_sample_video(dest: Path, duration_s: float = 2.0) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"testsrc2=size=640x360:rate=15:duration={duration_s}",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency=440:duration={duration_s}",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast",
            "-pix_fmt",
            "yuv420p",
            "-c:a",
            "aac",
            str(dest),
        ],
        capture_output=True,
        check=True,
    )


def test_modular_routes_end_to_end_and_security(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path / "_studio"))
    monkeypatch.setenv("STUDIO_VIDEO_ROOT", str(tmp_path / "videos"))
    monkeypatch.setenv("VIDEO_AGENT_JOBS_DIR", str(tmp_path / "jobs"))
    monkeypatch.delenv("STUDIO_PASSWORD", raising=False)

    client = TestClient(create_app())

    # 1. System endpoints
    assert client.get("/api/templates").json()["count"] == 12
    assert client.get("/api/luts").json()["count"] >= 4

    # 2. Create project via folder import
    proj_dir = tmp_path / "videos" / "test_proj"
    proj_dir.mkdir(parents=True)
    if shutil.which("ffmpeg"):
        _make_sample_video(proj_dir / "source.mp4", duration_s=1.5)
    else:
        return

    imp = client.post("/api/projects/import-folder", json={"folder": "test_proj"})
    assert imp.status_code == 200
    pid = imp.json()["project"]["id"]

    # 3. Path traversal guard must block escaping project folder
    assert client.get(f"/api/media/{pid}/../../_studio/studio.db").status_code in {403, 404}

    # 4. BrandKit + Manifest + Overlays + Tweaks + Preview
    bk = client.put(f"/api/projects/{pid}/brandkit", json={"channel_name": "Lanka Broadcast"})
    assert bk.status_code == 200 and bk.json()["brandkit"]["channel_name"] == "Lanka Broadcast"

    ov = client.post(
        f"/api/projects/{pid}/overlays/apply",
        json={"template_id": "floating_topic_pill", "params": {"step": "01", "topic": "සිංහල ටෙස්ට්"}, "start_s": 0.1, "duration_s": 1.0},
    )
    assert ov.status_code == 200
    oid = ov.json()["overlay"]["id"]

    tw = client.put(f"/api/projects/{pid}/tweaks/{oid}", json={"topic": {"dx": 15, "dy": 8}})
    assert tw.status_code == 200 and tw.json()["tweaks"]["overlays"][oid]["topic"]["dx"] == 15

    prev = client.get(f"/api/projects/{pid}/overlays/{oid}/preview")
    assert prev.status_code == 200 and "window.filmHost" in prev.text and "සිංහල ටෙස්ට්" in prev.text

    # 5. Frame Notes + Close-up Crop JPG + Resolve
    note = client.post(
        f"/api/projects/{pid}/notes",
        json={"timestamp_s": 0.5, "note": "Check pill placement", "bbox": [0.05, 0.05, 0.35, 0.2]},
    )
    assert note.status_code == 200
    nid = note.json()["note"]["id"]
    assert note.json()["note"]["crop_rel_path"]
    res_note = client.patch(f"/api/projects/{pid}/notes/{nid}", json={"status": "resolved", "resolution": "Done"})
    assert res_note.status_code == 200 and res_note.json()["note"]["status"] == "resolved"

    # 6. Immutable Version Snapshot & Non-Destructive Restore
    v1 = client.post(f"/api/projects/{pid}/versions", json={"action": "snapshot", "label": "Clean v1"})
    assert v1.status_code == 200 and v1.json()["version_id"] == "v001"
    v_list = client.get(f"/api/projects/{pid}/versions").json()
    assert v_list["count"] == 1

    # 7. Concurrent per-project lock safety (10 parallel tweak writers must not corrupt JSON)
    errors: list[Exception] = []

    def _writer(i: int) -> None:
        try:
            r = client.put(f"/api/projects/{pid}/tweaks/{oid}", json={f"el_{i}": {"dx": i}})
            assert r.status_code == 200
        except Exception as exc:
            errors.append(exc)

    threads = [threading.Thread(target=_writer, args=(i,)) for i in range(10)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors
    detail = client.get(f"/api/projects/{pid}").json()
    for i in range(10):
        assert detail["tweaks"]["overlays"][oid][f"el_{i}"]["dx"] == i


def test_unified_master_export_and_job_cancel(tmp_path: Path, monkeypatch) -> None:
    if not shutil.which("ffmpeg"):
        return
    from app.tools.jobs import cancel_background_job, start_background_job
    from app.tools.master_export import render_master_project
    from app.tools.motion_overlay import playwright_available
    from app.tools.templates import apply_motion_template

    monkeypatch.setenv("VIDEO_AGENT_JOBS_DIR", str(tmp_path / "jobs"))
    pdir = tmp_path / "master_proj"
    pdir.mkdir()
    src = pdir / "source.mp4"
    _make_sample_video(src, duration_s=1.2)

    apply_motion_template(
        pdir,
        "floating_topic_pill",
        params={"step": "01", "topic": "Master Test"},
        start_s=0.1,
        duration_s=0.6,
    )

    out_mp4 = pdir / "final" / "master_out.mp4"
    res = render_master_project(
        project_dir=str(pdir),
        source_path=str(src),
        out_path=str(out_mp4),
        include_overlays=playwright_available(),
        lut_path="broadcast_clean.cube",
        color_adjust={"exposure": 0.02, "contrast": 1.05, "saturation": 1.05},
        run_qc=True,
    )
    assert res["ok"] is True
    assert out_mp4.exists() and out_mp4.stat().st_size > 2000
    assert res["lut_applied"] == "broadcast_clean.cube"
    assert res["qc"] is not None and res["qc"]["overall_score"] >= 60.0
    if playwright_available():
        assert res["overlays_composited"] == 1

    # Verify job cancellation API works cleanly
    started = start_background_job("video_transcribe", {"video_path": str(tmp_path / "nope.mp4"), "out_dir": str(tmp_path)})
    cancelled = cancel_background_job(started["job_id"])
    assert cancelled["ok"] is True
    assert cancelled["status"] in {"cancelled", "failed"}


def test_v21_twelve_templates_and_faceless_motion_project(tmp_path: Path, monkeypatch) -> None:
    """Verify all 12 templates (incl. 3D & Data-Viz), create-motion API, and Full-Canvas MP4 render."""
    from fastapi.testclient import TestClient
    from app.server import create_app
    from app.tools.motion_overlay import playwright_available, render_html_overlay_video
    from app.tools.templates import MOTION_TEMPLATES, build_template_html, list_motion_templates

    cat = list_motion_templates()
    assert cat["count"] == 12
    for tid in ("animated_bar_chart", "kinetic_sinhala_hook", "social_comment_popup", "breaking_news_ticker", "three_d_stat_pillar", "three_d_phone_showcase"):
        assert tid in MOTION_TEMPLATES
        doc = build_template_html(tid, None, 5.0, {"colors": {}, "fonts": {}})
        assert "window.film" in doc and "data-va-id" in doc

    monkeypatch.setenv("VIDEO_AGENT_VIDEO_DIR", str(tmp_path))
    client = TestClient(create_app())
    r = client.post(
        "/api/projects/create-motion",
        json={"name": "Test_3D_Scene", "aspect": "9:16", "duration_s": 2.0, "template_id": "three_d_stat_pillar"},
    )
    assert r.status_code == 200
    proj = r.json()["project"]
    assert proj["width"] == 1080 and proj["height"] == 1920 and proj["source_path"] is None

    det = client.get(f"/api/projects/{proj['id']}").json()
    assert len(det["manifest"]["overlays"]) == 1
    ov = det["manifest"]["overlays"][0]
    assert ov["template_id"] == "three_d_stat_pillar"

    if playwright_available():
        html_file = Path(proj["dir_path"]) / ov["html_rel"]
        out_mp4 = Path(proj["dir_path"]) / "processed" / "faceless_3d.mp4"
        res = render_html_overlay_video(
            str(html_file),
            str(out_mp4),
            duration_s=0.4,
            width=540,
            height=960,
            fps=10.0,
            bg_color="#0A0E17",
            encoder="x264",
        )
        assert res["ok"] is True
        assert out_mp4.exists() and out_mp4.stat().st_size > 2000
