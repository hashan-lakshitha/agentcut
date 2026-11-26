"""Unified Video Agent Studio v2.0 project workspace state: project.json, brandkit.json, tweaks.json, frame notes & immutable versions."""

from __future__ import annotations

import copy
import json
import subprocess
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw

from app.paths import path_info, to_container_path

_LOCKS_GUARD = threading.Lock()
_PROJECT_LOCKS: dict[str, threading.RLock] = {}


def _project_lock(project_dir: str | Path) -> threading.RLock:
    """Return a reentrant per-project lock guarding concurrent Studio UI + MCP JSON writes."""
    key = str(to_container_path(str(project_dir)).resolve())
    with _LOCKS_GUARD:
        lk = _PROJECT_LOCKS.get(key)
        if lk is None:
            lk = threading.RLock()
            _PROJECT_LOCKS[key] = lk
        return lk


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


DEFAULT_BRANDKIT: dict[str, Any] = {
    "name": "Default Broadcast",
    "channel_name": "Video Agent Studio",
    "handle": "@videoagent",
    "colors": {
        "primary": "#F5B041",
        "accent": "#38BDF8",
        "surface": "#0B1120",
        "surface_alpha": 0.88,
        "text": "#F8FAFC",
        "muted": "#94A3B8",
        "danger": "#EF4444",
    },
    "fonts": {
        "sinhala": "Noto Sans Sinhala",
        "sinhala_fm": "FMBasuru x.ttf",
        "sinhala_font_mode": "fm",
        "tamil": "Noto Sans Tamil",
        "english": "Segoe UI Black.ttf",
        "mono": "DejaVu Sans Mono",
    },
    "safe_zones": {
        "pip_spare_bottom_right": True,
        "reel_bottom_margin_px": 420,
        "broadcast_bottom_margin_px": 78,
    },
    "logo_rel_path": None,
}

DEFAULT_COLOR_GRADE: dict[str, Any] = {
    "preset": "broadcast_lift",
    "lut_name": "",
    "lut_intensity": 1.0,
    "exposure": 0.0,      # -0.35 .. +0.35
    "contrast": 1.0,      # 0.70 .. 1.50
    "saturation": 1.0,    # 0.00 .. 1.80
    "warmth": 0.0,        # -0.20 .. +0.20 (blue <-> amber shift)
    "gamma": 1.0,         # 0.70 .. 1.50
    "vignette": 0.0,      # 0.00 .. 1.00
}


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return copy.deepcopy(default)
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return copy.deepcopy(default)


def _write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    tmp.replace(path)


def _resolve_dir(project_dir: str | Path) -> Path:
    p = to_container_path(str(project_dir)).resolve()
    p.mkdir(parents=True, exist_ok=True)
    return p


# ==================== MANIFEST (project.json) ====================


def load_manifest(project_dir: str | Path) -> dict[str, Any]:
    pdir = _resolve_dir(project_dir)
    default = {
        "schema_version": "2.0",
        "active_cutlist_rel": None,
        "overlays": [],
        "color_grade": copy.deepcopy(DEFAULT_COLOR_GRADE),
        "textcut": {"deleted_word_ids": [], "trim_pauses_over_s": None},
        "active_version": None,
        "updated_at": _now_iso(),
    }
    data = _read_json(pdir / "project.json", default)
    # Ensure nested defaults exist
    grade = copy.deepcopy(DEFAULT_COLOR_GRADE)
    grade.update(data.get("color_grade") or {})
    data["color_grade"] = grade
    data.setdefault("overlays", [])
    data.setdefault("textcut", {"deleted_word_ids": [], "trim_pauses_over_s": None})
    return data


def save_manifest(project_dir: str | Path, patch: dict[str, Any]) -> dict[str, Any]:
    pdir = _resolve_dir(project_dir)
    with _project_lock(pdir):
        cur = load_manifest(pdir)
        for k, v in patch.items():
            if k == "color_grade" and isinstance(v, dict):
                cur["color_grade"].update(v)
            elif k == "textcut" and isinstance(v, dict):
                cur["textcut"].update(v)
            else:
                cur[k] = v
        cur["updated_at"] = _now_iso()
        _write_json(pdir / "project.json", cur)
        return cur


# ==================== BRAND KIT (brandkit.json) ====================


def get_brandkit(project_dir: str | Path) -> dict[str, Any]:
    pdir = _resolve_dir(project_dir)
    raw = _read_json(pdir / "brandkit.json", {})
    out = copy.deepcopy(DEFAULT_BRANDKIT)
    for k, v in raw.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k].update(v)
        else:
            out[k] = v
    return out


def save_brandkit(project_dir: str | Path, updates: dict[str, Any]) -> dict[str, Any]:
    pdir = _resolve_dir(project_dir)
    with _project_lock(pdir):
        cur = get_brandkit(pdir)
        for k, v in updates.items():
            if isinstance(v, dict) and isinstance(cur.get(k), dict):
                cur[k].update(v)
            elif v is not None:
                cur[k] = v
        cur["updated_at"] = _now_iso()
        _write_json(pdir / "brandkit.json", cur)
        return cur


# ==================== NON-DESTRUCTIVE TWEAKS (tweaks.json) ====================


def load_tweaks(project_dir: str | Path) -> dict[str, Any]:
    """Load non-destructive human hand overrides keyed by overlay_id -> element_id -> props."""
    pdir = _resolve_dir(project_dir)
    return _read_json(pdir / "tweaks.json", {"overlays": {}, "updated_at": None})


def save_tweaks(project_dir: str | Path, overlay_id: str, element_tweaks: dict[str, Any]) -> dict[str, Any]:
    """Merge hand edits for a specific overlay without overwriting unrelated overlays or scene code."""
    pdir = _resolve_dir(project_dir)
    with _project_lock(pdir):
        data = load_tweaks(pdir)
        overlays = data.setdefault("overlays", {})
        existing = overlays.get(overlay_id) or {}
        for el_id, props in element_tweaks.items():
            if props is None:
                existing.pop(el_id, None)
            elif isinstance(props, dict):
                merged = dict(existing.get(el_id) or {})
                merged.update(props)
                existing[el_id] = merged
        overlays[overlay_id] = existing
        data["updated_at"] = _now_iso()
        _write_json(pdir / "tweaks.json", data)
        return data


# ==================== VISUAL FRAME NOTES (notes.json + note_crops/) ====================


def _extract_note_visuals(
    video_path: Path,
    timestamp_s: float,
    out_dir: Path,
    note_id: str,
    bbox: list[float] | None,
) -> tuple[Path | None, Path | None]:
    """Extract frame at timestamp_s, annotate bbox if given, and save a close-up crop JPG for AI inspection."""
    if not video_path.exists():
        return None, None
    out_dir.mkdir(parents=True, exist_ok=True)
    full_jpg = out_dir / f"note_{note_id}_frame.jpg"
    proc = subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-ss",
            f"{max(0.0, float(timestamp_s)):.3f}",
            "-i",
            str(video_path),
            "-frames:v",
            "1",
            "-q:v",
            "3",
            str(full_jpg),
        ],
        capture_output=True,
        text=True,
    )
    if proc.returncode != 0 or not full_jpg.exists():
        return None, None

    crop_jpg: Path | None = None
    if bbox and len(bbox) == 4:
        try:
            nx, ny, nw, nh = [float(v) for v in bbox]
            with Image.open(full_jpg) as img:
                w, h = img.size
                x0 = max(0, min(w - 2, int(round(nx * w))))
                y0 = max(0, min(h - 2, int(round(ny * h))))
                x1 = max(x0 + 2, min(w, int(round((nx + nw) * w))))
                y1 = max(y0 + 2, min(h, int(round((ny + nh) * h))))

                # Save padded close-up crop (20% margin around selection so agent has context)
                pad_x = max(24, int((x1 - x0) * 0.25))
                pad_y = max(24, int((y1 - y0) * 0.25))
                cx0 = max(0, x0 - pad_x)
                cy0 = max(0, y0 - pad_y)
                cx1 = min(w, x1 + pad_x)
                cy1 = min(h, y1 + pad_y)
                crop_img = img.crop((cx0, cy0, cx1, cy1))
                # Draw subtle target box inside crop
                cdraw = ImageDraw.Draw(crop_img)
                cdraw.rectangle([x0 - cx0, y0 - cy0, x1 - cx0, y1 - cy0], outline=(245, 176, 65), width=3)
                crop_jpg = out_dir / f"note_{note_id}_crop.jpg"
                crop_img.save(str(crop_jpg), quality=92)

                # Annotate full frame with red callout box
                annotated = img.copy()
                draw = ImageDraw.Draw(annotated)
                draw.rectangle([x0, y0, x1, y1], outline=(239, 68, 68), width=4)
                annotated.save(str(full_jpg), quality=90)
        except Exception:
            crop_jpg = None
    return full_jpg, crop_jpg


def list_frame_notes(project_dir: str | Path, status: str = "all") -> dict[str, Any]:
    """List pinned frame notes (with frame/crop paths) for both Studio UI and Antigravity MCP agent."""
    pdir = _resolve_dir(project_dir)
    raw = _read_json(pdir / "notes.json", {"notes": []})
    notes: list[dict[str, Any]] = raw.get("notes") or []
    st = (status or "all").strip().lower()
    if st in {"open", "resolved"}:
        filtered = [n for n in notes if n.get("status", "open") == st]
    else:
        filtered = list(notes)
    filtered.sort(key=lambda n: (float(n.get("timestamp_s", 0.0)), n.get("created_at", "")))
    return {
        "ok": True,
        "project_dir": path_info(pdir),
        "total": len(notes),
        "open_count": sum(1 for n in notes if n.get("status", "open") == "open"),
        "notes": filtered,
    }


def add_frame_note(
    project_dir: str | Path,
    timestamp_s: float,
    note: str,
    *,
    bbox: list[float] | None = None,
    video_path: str | None = None,
    author: str = "user",
    end_timestamp_s: float | None = None,
) -> dict[str, Any]:
    """Pin a visual note at timestamp_s (with optional normalized [x,y,w,h] bbox) and extract close-up crop JPG."""
    text = (note or "").strip()
    if not text:
        raise ValueError("Note text cannot be empty.")
    pdir = _resolve_dir(project_dir)
    raw = _read_json(pdir / "notes.json", {"notes": []})
    notes: list[dict[str, Any]] = raw.get("notes") or []

    note_id = uuid.uuid4().hex[:8]
    vid: Path | None = None
    if video_path:
        cand = to_container_path(video_path)
        if not cand.is_absolute():
            cand = (pdir / video_path).resolve()
        if cand.exists():
            vid = cand
    if vid is None:
        src = pdir / "source.mp4"
        if src.exists():
            vid = src

    norm_bbox: list[float] | None = None
    if bbox and len(bbox) == 4:
        norm_bbox = [round(max(0.0, min(1.0, float(v))), 4) for v in bbox]

    frame_p, crop_p = (None, None)
    if vid is not None:
        frame_p, crop_p = _extract_note_visuals(vid, float(timestamp_s), pdir / "note_crops", note_id, norm_bbox)

    entry: dict[str, Any] = {
        "id": note_id,
        "timestamp_s": round(max(0.0, float(timestamp_s)), 3),
        "end_timestamp_s": round(float(end_timestamp_s), 3) if end_timestamp_s is not None else None,
        "note": text,
        "bbox": norm_bbox,
        "author": author,
        "status": "open",
        "resolution": "",
        "frame_rel_path": frame_p.relative_to(pdir).as_posix() if frame_p and pdir in frame_p.parents else None,
        "crop_rel_path": crop_p.relative_to(pdir).as_posix() if crop_p and pdir in crop_p.parents else None,
        "frame": path_info(frame_p) if frame_p else None,
        "crop": path_info(crop_p) if crop_p else None,
        "created_at": _now_iso(),
        "resolved_at": None,
    }
    with _project_lock(pdir):
        raw = _read_json(pdir / "notes.json", {"notes": []})
        notes: list[dict[str, Any]] = raw.get("notes") or []
        notes.append(entry)
        _write_json(pdir / "notes.json", {"notes": notes, "updated_at": _now_iso()})
    return {"ok": True, "note": entry}


def resolve_frame_note(
    project_dir: str | Path,
    note_id: str,
    resolution: str = "",
    status: str = "resolved",
) -> dict[str, Any]:
    """Mark a frame note resolved (or reopen/delete it)."""
    pdir = _resolve_dir(project_dir)
    with _project_lock(pdir):
        raw = _read_json(pdir / "notes.json", {"notes": []})
        notes: list[dict[str, Any]] = raw.get("notes") or []
        st = (status or "resolved").strip().lower()

        if st == "deleted":
            before = len(notes)
            notes = [n for n in notes if n.get("id") != note_id]
            if len(notes) == before:
                raise KeyError(f"Frame note not found: {note_id}")
            _write_json(pdir / "notes.json", {"notes": notes, "updated_at": _now_iso()})
            return {"ok": True, "deleted": note_id}

        found = None
        for n in notes:
            if n.get("id") == note_id:
                n["status"] = "open" if st == "open" else "resolved"
                n["resolution"] = resolution.strip()
                n["resolved_at"] = _now_iso() if n["status"] == "resolved" else None
                found = n
                break
        if found is None:
            raise KeyError(f"Frame note not found: {note_id}")
        _write_json(pdir / "notes.json", {"notes": notes, "updated_at": _now_iso()})
        return {"ok": True, "note": found}


# ==================== IMMUTABLE PROJECT VERSIONS (versions/vNNN.json) ====================


def _versions_dir(pdir: Path) -> Path:
    d = pdir / "versions"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _next_version_id(vdir: Path) -> str:
    nums: list[int] = []
    for f in vdir.glob("v*.json"):
        stem = f.stem
        if stem[1:].isdigit():
            nums.append(int(stem[1:]))
    nxt = (max(nums) + 1) if nums else 1
    return f"v{nxt:03d}"


def manage_project_versions(
    project_dir: str | Path,
    action: str = "list",
    *,
    label: str = "",
    version_id: str | None = None,
    extra_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Snapshot, list, or non-destructively restore immutable project versions (restoring creates a new version)."""
    pdir = _resolve_dir(project_dir)
    vdir = _versions_dir(pdir)
    act = (action or "list").strip().lower()

    if act == "list":
        items: list[dict[str, Any]] = []
        for f in sorted(vdir.glob("v*.json"), reverse=True):
            try:
                snap = json.loads(f.read_text(encoding="utf-8"))
                items.append(
                    {
                        "version_id": snap["version_id"],
                        "label": snap.get("label", ""),
                        "created_at": snap.get("created_at"),
                        "restored_from": snap.get("restored_from"),
                        "overlay_count": len((snap.get("manifest") or {}).get("overlays") or []),
                        "open_notes": sum(
                            1 for n in ((snap.get("notes") or {}).get("notes") or []) if n.get("status") == "open"
                        ),
                    }
                )
            except Exception:
                continue
        manifest = load_manifest(pdir)
        return {
            "ok": True,
            "active_version": manifest.get("active_version"),
            "count": len(items),
            "versions": items,
        }

    if act == "snapshot":
        with _project_lock(pdir):
            vid = _next_version_id(vdir)
            manifest = load_manifest(pdir)
            manifest["active_version"] = vid
            snapshot = {
                "version_id": vid,
                "label": (label or f"Snapshot {vid}").strip(),
                "created_at": _now_iso(),
                "restored_from": None,
                "manifest": manifest,
                "brandkit": get_brandkit(pdir),
                "tweaks": load_tweaks(pdir),
                "notes": _read_json(pdir / "notes.json", {"notes": []}),
                "extra": extra_state or {},
            }
            _write_json(vdir / f"{vid}.json", snapshot)
            save_manifest(pdir, {"active_version": vid})
            return {
                "ok": True,
                "action": "snapshot",
                "version_id": vid,
                "label": snapshot["label"],
                "created_at": snapshot["created_at"],
                "file": path_info(vdir / f"{vid}.json"),
            }

    if act == "restore":
        if not version_id:
            raise ValueError("version_id is required for action='restore'.")
        with _project_lock(pdir):
            target_file = vdir / f"{version_id.strip()}.json"
            if not target_file.exists():
                raise FileNotFoundError(f"Version not found: {version_id}")
            target = json.loads(target_file.read_text(encoding="utf-8"))

            # Non-destructive restore: apply target state AND record a brand-new version (never deletes history)
            new_vid = _next_version_id(vdir)
            restored_manifest = copy.deepcopy(target.get("manifest") or {})
            restored_manifest["active_version"] = new_vid
            restored_manifest["updated_at"] = _now_iso()
            _write_json(pdir / "project.json", restored_manifest)
            _write_json(pdir / "brandkit.json", target.get("brandkit") or copy.deepcopy(DEFAULT_BRANDKIT))
            _write_json(pdir / "tweaks.json", target.get("tweaks") or {"overlays": {}})
            _write_json(pdir / "notes.json", target.get("notes") or {"notes": []})

            new_snap = {
                "version_id": new_vid,
                "label": (label or f"Restored from {version_id}").strip(),
                "created_at": _now_iso(),
                "restored_from": version_id.strip(),
                "manifest": restored_manifest,
                "brandkit": get_brandkit(pdir),
                "tweaks": load_tweaks(pdir),
                "notes": _read_json(pdir / "notes.json", {"notes": []}),
                "extra": target.get("extra") or {},
            }
            _write_json(vdir / f"{new_vid}.json", new_snap)
            return {
                "ok": True,
                "action": "restore",
                "version_id": new_vid,
                "restored_from": version_id.strip(),
                "label": new_snap["label"],
                "manifest": restored_manifest,
            }

    raise ValueError(f"Unsupported version action {action!r}; use 'list', 'snapshot', or 'restore'.")
