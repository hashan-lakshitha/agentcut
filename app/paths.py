"""Cross-platform Windows <-> Docker Linux path mapping and font resolution."""

from __future__ import annotations

import os
import sys
from functools import lru_cache
from pathlib import Path


def _env_str(key: str, default: str) -> str:
    val = os.environ.get(key, "").strip()
    return val if val else default


def get_mount_pairs() -> list[tuple[str, Path]]:
    """Return configured (host_dir_str, container_dir_path) mount pairs."""
    return [
        (
            _env_str("HOST_VIDEO_DIR", r"D:\video"),
            Path(_env_str("CONTAINER_VIDEO_DIR", "/data/video")),
        ),
        (
            _env_str("HOST_DOWNLOADS_DIR", r"C:\Users\r123t\Downloads"),
            Path(_env_str("CONTAINER_DOWNLOADS_DIR", "/data/downloads")),
        ),
        (
            _env_str("HOST_FONTS_DIR", r"D:\video-agent\fonts"),
            Path(_env_str("CONTAINER_FONTS_DIR", "/app/fonts")),
        ),
    ]


def _is_container_env() -> bool:
    """Return True when running inside the Linux Docker container."""
    return sys.platform != "win32" or Path("/.dockerenv").exists()


def _normalize_slash(p: str) -> str:
    return p.strip().replace("\\", "/").rstrip("/")


def to_container_path(raw: str, *, force_container: bool | None = None) -> Path:
    """Translate either a Windows host path or a container path into an active runtime Path."""
    cleaned = raw.strip()
    norm = _normalize_slash(cleaned)
    in_container = _is_container_env() if force_container is None else force_container

    for host_raw, cont_dir in get_mount_pairs():
        host_norm = _normalize_slash(host_raw)
        cont_norm = _normalize_slash(str(cont_dir))

        if in_container:
            if norm.lower() == host_norm.lower():
                return cont_dir
            if norm.lower().startswith(host_norm.lower() + "/"):
                tail = norm[len(host_norm) + 1 :]
                return cont_dir / tail
        else:
            if norm == cont_norm:
                return Path(host_raw)
            if norm.startswith(cont_norm + "/"):
                tail = norm[len(cont_norm) + 1 :]
                return Path(host_raw) / tail

    return Path(cleaned)


def to_host_path(path: Path | str) -> str:
    """Translate an active runtime Path back to the corresponding Windows host path."""
    norm = _normalize_slash(str(path))
    for host_raw, cont_dir in get_mount_pairs():
        cont_norm = _normalize_slash(str(cont_dir))
        host_clean = host_raw.rstrip("\\/")
        if norm == cont_norm:
            return host_clean
        if norm.startswith(cont_norm + "/"):
            tail = norm[len(cont_norm) + 1 :].replace("/", "\\")
            return f"{host_clean}\\{tail}"
    return str(path)


def path_info(path: Path | str) -> dict[str, str]:
    """Return both container and Windows host representations for a file path."""
    p = Path(path)
    return {
        "container_path": str(p),
        "host_path": to_host_path(p),
    }


def get_fonts_dir() -> Path:
    """Return the active custom fonts directory."""
    cont = Path(_env_str("CONTAINER_FONTS_DIR", "/app/fonts"))
    if _is_container_env() or cont.exists():
        return cont
    local = Path(__file__).resolve().parent.parent / "fonts"
    if local.exists():
        return local
    return Path(_env_str("HOST_FONTS_DIR", r"D:\video-agent\fonts"))


@lru_cache(maxsize=1)
def _scan_linux_system_fonts() -> dict[str, Path]:
    """Index TTF/TTC font filenames under standard Linux font directories."""
    index: dict[str, Path] = {}
    for root in (Path("/usr/share/fonts"), Path("/usr/local/share/fonts")):
        if not root.exists():
            continue
        for ext in ("*.ttf", "*.otf", "*.ttc"):
            for fp in root.rglob(ext):
                index.setdefault(fp.name.lower(), fp)
    return index


def resolve_system_font(role: str) -> tuple[str, Path | None]:
    """Resolve (ASS font family name, PIL TTF Path) cleanly for Linux Docker or Windows."""
    key = role.strip().lower()
    if sys.platform == "win32":
        win_fonts = Path(r"C:\Windows\Fonts")
        if key == "en":
            ttf = win_fonts / "segoeuib.ttf"
            return ("Segoe UI", ttf if ttf.exists() else None)
        ttf = win_fonts / "NirmalaB.ttf"
        if not ttf.exists():
            ttf = win_fonts / "Nirmala.ttc"
        return ("Nirmala UI", ttf if ttf.exists() else None)

    font_idx = _scan_linux_system_fonts()
    if key == "si":
        for fname in ("notosanssinhala-bold.ttf", "notosanssinhala-regular.ttf"):
            if fname in font_idx:
                return ("Noto Sans Sinhala", font_idx[fname])
        return ("Noto Sans Sinhala", font_idx.get("notosans-bold.ttf"))
    if key == "ta":
        for fname in ("notosanstamil-bold.ttf", "notosanstamil-regular.ttf"):
            if fname in font_idx:
                return ("Noto Sans Tamil", font_idx[fname])
        return ("Noto Sans Tamil", font_idx.get("notosans-bold.ttf"))

    for fname, fam in (
        ("notosans-bold.ttf", "Noto Sans"),
        ("notosans-regular.ttf", "Noto Sans"),
        ("dejavusans-bold.ttf", "DejaVu Sans"),
        ("liberationsans-bold.ttf", "Liberation Sans"),
    ):
        if fname in font_idx:
            return (fam, font_idx[fname])
    return ("DejaVu Sans", None)


def esc_filter_path(path: Path) -> str:
    """Escape a path for FFmpeg single-quoted filter option values."""
    s = str(path.resolve()).replace("\\", "/")
    s = s.replace(":", "\\:")
    s = s.replace("'", "\\'")
    return s
