"""SQLite persistence layer for Video Agent Studio projects, jobs, caption drafts, and settings."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.paths import to_container_path, to_host_path

_DB_LOCK = threading.Lock()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_studio_root() -> Path:
    """Return persistent directory for Studio SQLite DB and metadata."""
    env_dir = os.environ.get("STUDIO_DATA_DIR", "").strip()
    if env_dir:
        root = to_container_path(env_dir)
    else:
        video_root = to_container_path(os.environ.get("CONTAINER_VIDEO_DIR", "/data/video"))
        root = video_root / "_studio"
    root.mkdir(parents=True, exist_ok=True)
    return root


def get_video_root() -> Path:
    """Return active root directory where project media folders live."""
    env_dir = os.environ.get("STUDIO_VIDEO_ROOT", "").strip()
    if env_dir:
        p = to_container_path(env_dir)
    else:
        p = to_container_path(os.environ.get("CONTAINER_VIDEO_DIR", "/data/video"))
    p.mkdir(parents=True, exist_ok=True)
    return p


def get_db_path() -> Path:
    return get_studio_root() / "studio.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(get_db_path()), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_db() -> None:
    """Create tables if they do not exist."""
    with _DB_LOCK:
        conn = _connect()
        try:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS projects (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    dir_path TEXT NOT NULL,
                    source_path TEXT,
                    source_url TEXT,
                    duration_s REAL,
                    width INTEGER,
                    height INTEGER,
                    fps REAL,
                    status TEXT NOT NULL DEFAULT 'ready',
                    metadata_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    project_id TEXT,
                    tool_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    started_at TEXT NOT NULL,
                    finished_at TEXT,
                    elapsed_s REAL DEFAULT 0.0,
                    arguments_json TEXT NOT NULL DEFAULT '{}',
                    result_json TEXT,
                    error TEXT
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS caption_drafts (
                    project_id TEXT PRIMARY KEY,
                    mode TEXT NOT NULL DEFAULT 'phrase',
                    language TEXT NOT NULL DEFAULT 'si',
                    preset TEXT NOT NULL DEFAULT 'broadcast_16_9',
                    font_file TEXT NOT NULL DEFAULT 'FMRashmee x.ttf',
                    engine TEXT NOT NULL DEFAULT 'fm',
                    events_json TEXT NOT NULL DEFAULT '[]',
                    last_ass_path TEXT,
                    last_proof_path TEXT,
                    updated_at TEXT NOT NULL
                );
                """
            )
            conn.commit()
        finally:
            conn.close()


# ==================== SETTINGS ====================

DEFAULT_SETTINGS: dict[str, str] = {
    "ai_provider": "gemini",
    "ai_api_key": "",
    "ai_model": "gemini-2.5-flash",
    "ai_base_url": "https://api.openai.com/v1",
    "pexels_api_key": "",
    "pixabay_api_key": "",
    "default_whisper_model": "sinhala_best",
    "default_encoder": "auto",
}


def get_all_settings(mask_secrets: bool = False) -> dict[str, Any]:
    init_db()
    vals = dict(DEFAULT_SETTINGS)
    # Seed from env if unset in DB
    if os.environ.get("GEMINI_API_KEY"):
        vals["ai_api_key"] = os.environ["GEMINI_API_KEY"]
    elif os.environ.get("AI_API_KEY"):
        vals["ai_api_key"] = os.environ["AI_API_KEY"]
    if os.environ.get("PEXELS_API_KEY"):
        vals["pexels_api_key"] = os.environ["PEXELS_API_KEY"]
    if os.environ.get("PIXABAY_API_KEY"):
        vals["pixabay_api_key"] = os.environ["PIXABAY_API_KEY"]

    with _DB_LOCK:
        conn = _connect()
        try:
            for row in conn.execute("SELECT key, value FROM settings").fetchall():
                vals[row["key"]] = row["value"]
        finally:
            conn.close()

    if mask_secrets:
        out: dict[str, Any] = dict(vals)
        for sec_k in ("ai_api_key", "pexels_api_key", "pixabay_api_key"):
            raw = vals.get(sec_k, "")
            out[f"{sec_k}_configured"] = bool(raw)
            out[sec_k] = (raw[:4] + "…" + raw[-4:]) if len(raw) > 10 else ("••••" if raw else "")
        return out
    return vals


def update_settings(updates: dict[str, Any]) -> dict[str, Any]:
    init_db()
    now = _now_iso()
    allowed = set(DEFAULT_SETTINGS.keys())
    with _DB_LOCK:
        conn = _connect()
        try:
            for k, v in updates.items():
                if k not in allowed or v is None:
                    continue
                sval = str(v).strip()
                # Ignore masked placeholder echoes from frontend
                if k in {"ai_api_key", "pexels_api_key", "pixabay_api_key"} and ("…" in sval or sval == "••••"):
                    continue
                conn.execute(
                    "INSERT INTO settings(key, value, updated_at) VALUES(?, ?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at",
                    (k, sval, now),
                )
            conn.commit()
        finally:
            conn.close()

    # Sync Pexels/Pixabay into live os.environ for broll.py
    live = get_all_settings(mask_secrets=False)
    if live.get("pexels_api_key"):
        os.environ["PEXELS_API_KEY"] = live["pexels_api_key"]
    if live.get("pixabay_api_key"):
        os.environ["PIXABAY_API_KEY"] = live["pixabay_api_key"]
    return get_all_settings(mask_secrets=True)


# ==================== PROJECTS ====================


def _project_row_to_dict(row: sqlite3.Row) -> dict[str, Any]:
    meta = {}
    try:
        meta = json.loads(row["metadata_json"] or "{}")
    except Exception:
        meta = {}
    dir_p = Path(row["dir_path"])
    src_p = Path(row["source_path"]) if row["source_path"] else None
    return {
        "id": row["id"],
        "name": row["name"],
        "dir_path": str(dir_p),
        "host_dir_path": to_host_path(dir_p),
        "source_path": str(src_p) if src_p else None,
        "host_source_path": to_host_path(src_p) if src_p else None,
        "source_exists": bool(src_p and src_p.exists()),
        "source_url": row["source_url"],
        "duration_s": row["duration_s"],
        "width": row["width"],
        "height": row["height"],
        "fps": row["fps"],
        "status": row["status"],
        "metadata": meta,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


def create_project(
    name: str,
    dir_path: Path,
    source_path: Path | None = None,
    source_url: str | None = None,
    probe: dict[str, Any] | None = None,
    status: str = "ready",
    project_id: str | None = None,
) -> dict[str, Any]:
    init_db()
    pid = project_id or uuid.uuid4().hex[:10]
    now = _now_iso()
    dur = probe.get("duration_s") if probe else None
    v = (probe or {}).get("video") or {}
    meta = {"probe": probe} if probe else {}

    with _DB_LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO projects(id, name, dir_path, source_path, source_url, duration_s, width, height, fps, status, metadata_json, created_at, updated_at)
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    pid,
                    name,
                    str(dir_path),
                    str(source_path) if source_path else None,
                    source_url,
                    dur,
                    v.get("width"),
                    v.get("height"),
                    v.get("fps"),
                    status,
                    json.dumps(meta, ensure_ascii=False, default=str),
                    now,
                    now,
                ),
            )
            conn.commit()
            row = conn.execute("SELECT * FROM projects WHERE id=?", (pid,)).fetchone()
        finally:
            conn.close()
    assert row is not None
    return _project_row_to_dict(row)


def update_project(
    project_id: str,
    *,
    name: str | None = None,
    source_path: Path | None = None,
    probe: dict[str, Any] | None = None,
    status: str | None = None,
    meta_patch: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    init_db()
    with _DB_LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
            if row is None:
                return None
            meta = json.loads(row["metadata_json"] or "{}")
            if probe is not None:
                meta["probe"] = probe
            if meta_patch:
                meta.update(meta_patch)

            v = (probe or {}).get("video") or {}
            conn.execute(
                """
                UPDATE projects
                SET name=?, source_path=?, duration_s=?, width=?, height=?, fps=?, status=?, metadata_json=?, updated_at=?
                WHERE id=?
                """,
                (
                    name if name is not None else row["name"],
                    str(source_path) if source_path is not None else row["source_path"],
                    probe.get("duration_s") if probe is not None else row["duration_s"],
                    v.get("width") if probe is not None else row["width"],
                    v.get("height") if probe is not None else row["height"],
                    v.get("fps") if probe is not None else row["fps"],
                    status if status is not None else row["status"],
                    json.dumps(meta, ensure_ascii=False, default=str),
                    _now_iso(),
                    project_id,
                ),
            )
            conn.commit()
            updated = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        finally:
            conn.close()
    return _project_row_to_dict(updated) if updated else None


def get_project(project_id: str) -> dict[str, Any] | None:
    init_db()
    with _DB_LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
        finally:
            conn.close()
    return _project_row_to_dict(row) if row else None


def list_projects() -> list[dict[str, Any]]:
    init_db()
    with _DB_LOCK:
        conn = _connect()
        try:
            rows = conn.execute("SELECT * FROM projects ORDER BY updated_at DESC").fetchall()
        finally:
            conn.close()
    return [_project_row_to_dict(r) for r in rows]


def delete_project(project_id: str) -> dict[str, Any] | None:
    init_db()
    with _DB_LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM projects WHERE id=?", (project_id,)).fetchone()
            if row is None:
                return None
            proj = _project_row_to_dict(row)
            conn.execute("DELETE FROM caption_drafts WHERE project_id=?", (project_id,))
            conn.execute("DELETE FROM projects WHERE id=?", (project_id,))
            conn.commit()
        finally:
            conn.close()
    return proj


# ==================== CAPTION DRAFTS ====================


def save_caption_draft(
    project_id: str,
    *,
    engine: str,
    mode: str,
    language: str,
    preset: str,
    font_file: str,
    events: list[dict[str, Any]],
    last_ass_path: str | None = None,
    last_proof_path: str | None = None,
) -> dict[str, Any]:
    init_db()
    now = _now_iso()
    with _DB_LOCK:
        conn = _connect()
        try:
            conn.execute(
                """
                INSERT INTO caption_drafts(project_id, engine, mode, language, preset, font_file, events_json, last_ass_path, last_proof_path, updated_at)
                VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(project_id) DO UPDATE SET
                    engine=excluded.engine,
                    mode=excluded.mode,
                    language=excluded.language,
                    preset=excluded.preset,
                    font_file=excluded.font_file,
                    events_json=excluded.events_json,
                    last_ass_path=COALESCE(excluded.last_ass_path, caption_drafts.last_ass_path),
                    last_proof_path=COALESCE(excluded.last_proof_path, caption_drafts.last_proof_path),
                    updated_at=excluded.updated_at
                """,
                (
                    project_id,
                    engine,
                    mode,
                    language,
                    preset,
                    font_file,
                    json.dumps(events, ensure_ascii=False),
                    last_ass_path,
                    last_proof_path,
                    now,
                ),
            )
            conn.commit()
        finally:
            conn.close()
    return get_caption_draft(project_id) or {}


def get_caption_draft(project_id: str) -> dict[str, Any] | None:
    init_db()
    with _DB_LOCK:
        conn = _connect()
        try:
            row = conn.execute("SELECT * FROM caption_drafts WHERE project_id=?", (project_id,)).fetchone()
        finally:
            conn.close()
    if not row:
        return None
    return {
        "project_id": row["project_id"],
        "engine": row["engine"],
        "mode": row["mode"],
        "language": row["language"],
        "preset": row["preset"],
        "font_file": row["font_file"],
        "events": json.loads(row["events_json"] or "[]"),
        "last_ass_path": row["last_ass_path"],
        "last_proof_path": row["last_proof_path"],
        "updated_at": row["updated_at"],
    }


# ==================== JOBS SYNC ====================


def upsert_job_record(record: dict[str, Any], project_id: str | None = None) -> None:
    """Best-effort mirror of background job state into SQLite."""
    try:
        init_db()
        with _DB_LOCK:
            conn = _connect()
            try:
                conn.execute(
                    """
                    INSERT INTO jobs(job_id, project_id, tool_name, status, started_at, finished_at, elapsed_s, arguments_json, result_json, error)
                    VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(job_id) DO UPDATE SET
                        project_id=COALESCE(excluded.project_id, jobs.project_id),
                        status=excluded.status,
                        finished_at=excluded.finished_at,
                        elapsed_s=excluded.elapsed_s,
                        result_json=excluded.result_json,
                        error=excluded.error
                    """,
                    (
                        record["job_id"],
                        project_id or record.get("project_id"),
                        record["tool_name"],
                        record["status"],
                        record["started_at"],
                        record.get("finished_at"),
                        float(record.get("elapsed_s") or 0.0),
                        json.dumps(record.get("arguments") or {}, ensure_ascii=False, default=str),
                        json.dumps(record.get("result"), ensure_ascii=False, default=str) if record.get("result") is not None else None,
                        record.get("error"),
                    ),
                )
                conn.commit()
            finally:
                conn.close()
    except Exception:
        pass
