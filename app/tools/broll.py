"""Free stock B-roll search & download via Pexels, Pixabay, or keyless Wikimedia Commons."""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Any

import requests

from app.paths import path_info, to_container_path

HEADERS = {"User-Agent": "VideoAgentMCP/0.2 (+https://github.com/local/video-agent)"}


def _pick_pexels(query: str, orientation: str, max_results: int, api_key: str) -> list[dict[str, Any]]:
    r = requests.get(
        "https://api.pexels.com/videos/search",
        headers={"Authorization": api_key, **HEADERS},
        params={"query": query, "orientation": orientation, "per_page": max_results},
        timeout=20,
    )
    r.raise_for_status()
    items: list[dict[str, Any]] = []
    for vid in r.json().get("videos", [])[:max_results]:
        files = vid.get("video_files") or []
        mp4s = [f for f in files if f.get("file_type") == "video/mp4"] or files
        best = max(mp4s, key=lambda x: min(1920, int(x.get("width") or 0))) if mp4s else None
        if not best:
            continue
        items.append(
            {
                "provider": "pexels",
                "id": str(vid.get("id")),
                "duration_s": vid.get("duration"),
                "width": best.get("width"),
                "height": best.get("height"),
                "download_url": best.get("link"),
                "ext": ".mp4",
            }
        )
    return items


def _pick_pixabay(query: str, max_results: int, api_key: str) -> list[dict[str, Any]]:
    r = requests.get(
        "https://pixabay.com/api/videos/",
        headers=HEADERS,
        params={"key": api_key, "q": query, "per_page": max_results},
        timeout=20,
    )
    r.raise_for_status()
    items: list[dict[str, Any]] = []
    for vid in r.json().get("hits", [])[:max_results]:
        vids = vid.get("videos", {})
        best = vids.get("large") or vids.get("medium") or vids.get("small")
        if not best or not best.get("url"):
            continue
        items.append(
            {
                "provider": "pixabay",
                "id": str(vid.get("id")),
                "duration_s": vid.get("duration"),
                "width": best.get("width"),
                "height": best.get("height"),
                "download_url": best["url"],
                "ext": ".mp4",
            }
        )
    return items


def _pick_wikimedia(query: str, max_results: int) -> list[dict[str, Any]]:
    r = requests.get(
        "https://commons.wikimedia.org/w/api.php",
        headers=HEADERS,
        params={
            "action": "query",
            "generator": "search",
            "gsrnamespace": "6",
            "gsrsearch": f"{query} filetype:video|bitmap",
            "gsrlimit": max(max_results * 3, 8),
            "prop": "imageinfo",
            "iiprop": "url|mime|size",
            "format": "json",
        },
        timeout=20,
    )
    r.raise_for_status()
    pages = (r.json().get("query") or {}).get("pages") or {}
    items: list[dict[str, Any]] = []
    for pid, page in pages.items():
        infos = page.get("imageinfo") or []
        if not infos:
            continue
        info = infos[0]
        url = info.get("url", "")
        mime = info.get("mime", "")
        ext = Path(url.split("?")[0]).suffix.lower() or (".webm" if "video" in mime else ".jpg")
        items.append(
            {
                "provider": "wikimedia",
                "id": str(pid),
                "title": page.get("title"),
                "mime": mime,
                "download_url": url,
                "ext": ext,
            }
        )
        if len(items) >= max_results:
            break
    return items


def search_download_broll(
    query: str,
    out_dir: str,
    provider: str = "auto",
    orientation: str = "portrait",
    max_results: int = 3,
    download: bool = True,
) -> dict[str, Any]:
    """Search Pexels, Pixabay, or keyless Wikimedia Commons for B-roll and optionally download locally."""
    dest = to_container_path(out_dir)
    if download:
        dest.mkdir(parents=True, exist_ok=True)

    prov = (provider or "auto").strip().lower()
    pexels_key = os.environ.get("PEXELS_API_KEY", "").strip()
    pixabay_key = os.environ.get("PIXABAY_API_KEY", "").strip()

    chosen_provider = prov
    if prov == "auto":
        if pexels_key:
            chosen_provider = "pexels"
        elif pixabay_key:
            chosen_provider = "pixabay"
        else:
            chosen_provider = "wikimedia"

    if chosen_provider == "pexels":
        if not pexels_key:
            raise RuntimeError("PEXELS_API_KEY is not set.")
        items = _pick_pexels(query, orientation, max_results, pexels_key)
    elif chosen_provider == "pixabay":
        if not pixabay_key:
            raise RuntimeError("PIXABAY_API_KEY is not set.")
        items = _pick_pixabay(query, max_results, pixabay_key)
    elif chosen_provider == "wikimedia":
        items = _pick_wikimedia(query, max_results)
    else:
        raise ValueError(f"Unsupported B-roll provider {provider!r}; use auto, pexels, pixabay, or wikimedia.")

    if download:
        slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", query.strip().lower()).strip("_") or "broll"
        for idx, item in enumerate(items, start=1):
            fname = f"{slug}_{chosen_provider}_{idx}{item['ext']}"
            target = dest / fname
            with requests.get(item["download_url"], headers=HEADERS, stream=True, timeout=60) as r:
                r.raise_for_status()
                with target.open("wb") as fh:
                    for chunk in r.iter_content(chunk_size=65536):
                        if chunk:
                            fh.write(chunk)
            item["file"] = path_info(target)

    return {
        "ok": True,
        "provider": chosen_provider,
        "query": query,
        "count": len(items),
        "items": items,
    }
