"""Thread-pooled asynchronous background job engine with cancellation, disk snapshots & SQLite mirror."""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
import traceback
import uuid
from concurrent.futures import Future, ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from app.db import upsert_job_record
from app.tools.audio_ai import clean_audio, mix_bgm_ducked
from app.tools.autocut import auto_cut_talking_head
from app.tools.broll import search_download_broll
from app.tools.editor import join_talking_head, reframe_or_compress, render_broadcast_edit
from app.tools.highlights import extract_clips, find_highlights
from app.tools.ingest import download_video, extract_inspect_assets
from app.tools.master_export import render_master_project
from app.tools.motion_overlay import render_html_overlay_video
from app.tools.smart_reframe import smart_reframe_vertical
from app.tools.transcribe import transcribe_video
from app.tools.tts import generate_tts

_LOCK = threading.Lock()
_JOBS: dict[str, dict[str, Any]] = {}
_FUTURES: dict[str, Future[Any]] = {}
_CANCEL_EVENTS: dict[str, threading.Event] = {}
_SUBPROCS: dict[str, list[subprocess.Popen[Any]]] = {}
_EXECUTOR: ThreadPoolExecutor | None = None

JOB_REGISTRY: dict[str, Callable[..., dict[str, Any]]] = {
    "video_download": download_video,
    "video_extract_inspect": extract_inspect_assets,
    "video_transcribe": transcribe_video,
    "video_find_highlights": find_highlights,
    "video_extract_clips": extract_clips,
    "video_clean_audio": clean_audio,
    "audio_mix_bgm": mix_bgm_ducked,
    "audio_tts_generate": generate_tts,
    "broll_search_download": search_download_broll,
    "video_smart_reframe": smart_reframe_vertical,
    "video_auto_cut_talking_head": auto_cut_talking_head,
    "video_join_talking_head": join_talking_head,
    "video_render_broadcast": render_broadcast_edit,
    "video_render_master": render_master_project,
    "video_reframe": reframe_or_compress,
    "video_render_html_overlay": render_html_overlay_video,
}


def get_jobs_dir() -> Path:
    """Return persistent directory used for job state snapshots."""
    p = Path(os.environ.get("VIDEO_AGENT_JOBS_DIR", "/tmp/video_agent_jobs"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def _get_executor() -> ThreadPoolExecutor:
    global _EXECUTOR
    if _EXECUTOR is None:
        _EXECUTOR = ThreadPoolExecutor(max_workers=2, thread_name_prefix="video-job")
    return _EXECUTOR


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _persist_job(record: dict[str, Any]) -> None:
    snap = get_jobs_dir() / f"{record['job_id']}.json"
    tmp = get_jobs_dir() / f"{record['job_id']}.json.tmp"
    tmp.write_text(json.dumps(record, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    tmp.replace(snap)
    upsert_job_record(record, project_id=record.get("project_id"))


def _load_job_from_disk(job_id: str) -> dict[str, Any] | None:
    snap = get_jobs_dir() / f"{job_id}.json"
    if not snap.exists():
        return None
    try:
        return json.loads(snap.read_text(encoding="utf-8"))
    except Exception:
        return None


def _execute_job(
    job_id: str,
    fn: Callable[..., dict[str, Any]],
    arguments: dict[str, Any],
    started_mono: float,
    on_complete: Callable[[dict[str, Any]], None] | None = None,
) -> None:
    cancel_ev = _CANCEL_EVENTS.get(job_id)
    if cancel_ev and cancel_ev.is_set():
        with _LOCK:
            rec = _JOBS[job_id]
            rec["status"] = "cancelled"
            rec["finished_at"] = _now_iso()
            rec["elapsed_s"] = round(time.monotonic() - started_mono, 2)
            _persist_job(rec)
        return

    try:
        result = fn(**arguments)
        with _LOCK:
            rec = _JOBS[job_id]
            if cancel_ev and cancel_ev.is_set():
                rec["status"] = "cancelled"
            else:
                rec["status"] = "completed"
                rec["result"] = result
            rec["finished_at"] = _now_iso()
            rec["elapsed_s"] = round(time.monotonic() - started_mono, 2)
            _persist_job(rec)
        if on_complete is not None and not (cancel_ev and cancel_ev.is_set()):
            try:
                on_complete(result)
            except Exception:
                pass
    except Exception as exc:
        with _LOCK:
            rec = _JOBS[job_id]
            rec["status"] = "cancelled" if (cancel_ev and cancel_ev.is_set()) else "failed"
            rec["finished_at"] = _now_iso()
            rec["elapsed_s"] = round(time.monotonic() - started_mono, 2)
            rec["error"] = "Cancelled by user." if rec["status"] == "cancelled" else str(exc)
            if rec["status"] == "failed":
                rec["traceback"] = traceback.format_exc()[-2000:]
            _persist_job(rec)
    finally:
        with _LOCK:
            _SUBPROCS.pop(job_id, None)


def start_background_job(
    tool_name: str,
    arguments: dict[str, Any] | None = None,
    *,
    project_id: str | None = None,
    on_complete: Callable[[dict[str, Any]], None] | None = None,
) -> dict[str, Any]:
    """Enqueue any long-running whitelisted Video Agent tool asynchronously and return its job_id immediately."""
    name = (tool_name or "").strip()
    if name not in JOB_REGISTRY:
        raise ValueError(f"Unsupported background tool {tool_name!r}; allowed: {sorted(JOB_REGISTRY)}")

    fn = JOB_REGISTRY[name]
    args_copy = dict(arguments or {})
    job_id = uuid.uuid4().hex[:10]
    started_at = _now_iso()
    started_mono = time.monotonic()

    record: dict[str, Any] = {
        "job_id": job_id,
        "project_id": project_id,
        "tool_name": name,
        "status": "running",
        "started_at": started_at,
        "_started_mono": started_mono,
        "finished_at": None,
        "elapsed_s": 0.0,
        "arguments": args_copy,
        "result": None,
        "error": None,
    }
    with _LOCK:
        _JOBS[job_id] = record
        _CANCEL_EVENTS[job_id] = threading.Event()
        _SUBPROCS[job_id] = []
        _persist_job(record)

    fut = _get_executor().submit(_execute_job, job_id, fn, args_copy, started_mono, on_complete)
    with _LOCK:
        _FUTURES[job_id] = fut

    return {
        "ok": True,
        "job_id": job_id,
        "project_id": project_id,
        "tool_name": name,
        "status": "running",
        "started_at": started_at,
    }


def cancel_background_job(job_id: str) -> dict[str, Any]:
    """Request cooperative cancellation of a queued/running background job and terminate any registered child subprocesses."""
    jid = (job_id or "").strip()
    with _LOCK:
        rec = _JOBS.get(jid)
        if rec is None:
            disk = _load_job_from_disk(jid)
            if disk is None:
                raise KeyError(f"Unknown job_id: {job_id}")
            return {"ok": True, "job_id": jid, "status": disk.get("status"), "cancelled": False}

        if rec["status"] in {"completed", "failed", "cancelled"}:
            return {"ok": True, "job_id": jid, "status": rec["status"], "cancelled": rec["status"] == "cancelled"}

        ev = _CANCEL_EVENTS.get(jid)
        if ev:
            ev.set()
        fut = _FUTURES.get(jid)
        cancelled_before_start = bool(fut and fut.cancel())
        for proc in list(_SUBPROCS.get(jid) or []):
            try:
                proc.terminate()
            except Exception:
                pass
        rec["status"] = "cancelled"
        rec["finished_at"] = _now_iso()
        rec["error"] = "Cancelled by user."
        if "_started_mono" in rec:
            rec["elapsed_s"] = round(time.monotonic() - float(rec["_started_mono"]), 2)
        _persist_job(rec)
        return {
            "ok": True,
            "job_id": jid,
            "status": "cancelled",
            "cancelled": True,
            "cancelled_before_start": cancelled_before_start,
        }


def _public_view(rec: dict[str, Any], include_result: bool = True) -> dict[str, Any]:
    view = {
        "job_id": rec["job_id"],
        "project_id": rec.get("project_id"),
        "tool_name": rec["tool_name"],
        "status": rec["status"],
        "started_at": rec["started_at"],
        "finished_at": rec.get("finished_at"),
        "elapsed_s": (
            round(time.monotonic() - float(rec["_started_mono"]), 2)
            if rec["status"] == "running" and "_started_mono" in rec
            else rec.get("elapsed_s", 0.0)
        ),
        "error": rec.get("error"),
    }
    if include_result:
        view["result"] = rec.get("result")
        if rec.get("traceback"):
            view["traceback"] = rec["traceback"]
    return view


def get_job_status(job_id: str | None = None, *, project_id: str | None = None) -> dict[str, Any]:
    """Return status/elapsed/result for a single job_id, or summarize all recent background jobs."""
    if job_id is not None:
        jid = job_id.strip()
        with _LOCK:
            rec = _JOBS.get(jid)
            if rec is not None:
                return {"ok": True, **_public_view(rec, include_result=True)}
        disk_rec = _load_job_from_disk(jid)
        if disk_rec is not None:
            return {"ok": True, **_public_view(disk_rec, include_result=True)}
        raise KeyError(f"Unknown job_id: {job_id}")

    with _LOCK:
        mem_ids = set(_JOBS.keys())
        summaries = [_public_view(rec, include_result=False) for rec in _JOBS.values()]

    for snap in sorted(get_jobs_dir().glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)[:40]:
        jid = snap.stem
        if jid in mem_ids:
            continue
        disk_rec = _load_job_from_disk(jid)
        if disk_rec:
            summaries.append(_public_view(disk_rec, include_result=False))

    if project_id:
        summaries = [s for s in summaries if s.get("project_id") == project_id]

    summaries.sort(key=lambda item: item.get("started_at") or "", reverse=True)
    return {
        "ok": True,
        "count": len(summaries),
        "jobs": summaries[:30],
    }
