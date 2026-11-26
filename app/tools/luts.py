"""OpenFilm-inspired .cube 3D LUT manager and parametric FFmpeg color grading chain builder."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from app.paths import esc_filter_path, path_info, to_container_path


def get_luts_dir() -> Path:
    """Return workspace library/luts directory (creating starter skin-safe .cube LUTs if missing)."""
    candidates = [
        Path("/app/library/luts"),
        Path(__file__).resolve().parent.parent.parent / "library" / "luts",
    ]
    base = candidates[0] if Path("/app").exists() and Path("/app/app").exists() else candidates[1]
    base.mkdir(parents=True, exist_ok=True)
    ensure_builtin_luts(base)
    return base


def _clamp01(v: float) -> float:
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def _s_curve(x: float, strength: float) -> float:
    # Smooth S-curve around 0.5 preserving black/white endpoints
    return _clamp01(x + strength * math.sin(2.0 * math.pi * x) * -0.5)


def _write_cube_lut(path: Path, title: str, transform_fn, size: int = 17) -> None:
    lines = [
        f'TITLE "{title}"',
        f"LUT_3D_SIZE {size}",
        "DOMAIN_MIN 0.0 0.0 0.0",
        "DOMAIN_MAX 1.0 1.0 1.0",
    ]
    # Standard .cube order: R fastest, then G, then B slowest
    denom = float(size - 1)
    for bi in range(size):
        b = bi / denom
        for gi in range(size):
            g = gi / denom
            for ri in range(size):
                r = ri / denom
                nr, ng, nb = transform_fn(r, g, b)
                lines.append(f"{_clamp01(nr):.6f} {_clamp01(ng):.6f} {_clamp01(nb):.6f}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _lut_broadcast_clean(r: float, g: float, b: float) -> tuple[float, float, float]:
    # Gentle lift + clean S-curve + slight neutral shadow stabilization (skin-safe)
    r1 = _s_curve(r ** 0.94, 0.06)
    g1 = _s_curve(g ** 0.94, 0.06)
    b1 = _s_curve(b ** 0.93, 0.06)
    luma = 0.2126 * r1 + 0.7152 * g1 + 0.0722 * b1
    sat = 1.08
    return luma + (r1 - luma) * sat, luma + (g1 - luma) * sat, luma + (b1 - luma) * sat


def _lut_warm_documentary(r: float, g: float, b: float) -> tuple[float, float, float]:
    r1 = _s_curve(r, 0.09)
    g1 = _s_curve(g, 0.08)
    b1 = _s_curve(b, 0.09)
    # Warm golden midtones/highlights, deep shadows
    r1 = r1 + 0.028 * (r1 * (1.0 - r1) * 4.0)
    g1 = g1 + 0.010 * (g1 * (1.0 - g1) * 4.0)
    b1 = b1 - 0.025 * (b1 * (1.0 - b1) * 4.0)
    return r1, g1, b1


def _lut_teal_cinema(r: float, g: float, b: float) -> tuple[float, float, float]:
    r1 = _s_curve(r, 0.11)
    g1 = _s_curve(g, 0.10)
    b1 = _s_curve(b, 0.11)
    luma = 0.2126 * r1 + 0.7152 * g1 + 0.0722 * b1
    shadow = max(0.0, 1.0 - luma * 2.0)
    high = max(0.0, (luma - 0.45) * 1.8)
    r1 = r1 - 0.032 * shadow + 0.028 * high
    g1 = g1 + 0.012 * shadow + 0.008 * high
    b1 = b1 + 0.038 * shadow - 0.024 * high
    return r1, g1, b1


def _lut_crisp_social(r: float, g: float, b: float) -> tuple[float, float, float]:
    r1 = _s_curve(r ** 0.96, 0.10)
    g1 = _s_curve(g ** 0.96, 0.10)
    b1 = _s_curve(b ** 0.95, 0.10)
    luma = 0.2126 * r1 + 0.7152 * g1 + 0.0722 * b1
    sat = 1.14
    return luma + (r1 - luma) * sat, luma + (g1 - luma) * sat, luma + (b1 - luma) * sat


BUILTIN_LUTS = {
    "broadcast_clean.cube": ("Broadcast Clean", _lut_broadcast_clean),
    "warm_documentary.cube": ("Warm Documentary", _lut_warm_documentary),
    "teal_cinema.cube": ("Teal Cinema", _lut_teal_cinema),
    "crisp_social.cube": ("Crisp Social Reel", _lut_crisp_social),
}


def ensure_builtin_luts(luts_dir: Path) -> None:
    for fname, (title, fn) in BUILTIN_LUTS.items():
        target = luts_dir / fname
        if not target.exists():
            _write_cube_lut(target, title, fn, size=17)


def list_luts() -> dict[str, Any]:
    """List built-in and custom .cube 3D LUT files."""
    ldir = get_luts_dir()
    items: list[dict[str, Any]] = []
    for p in sorted(ldir.glob("*.cube")):
        title = p.stem.replace("_", " ").title()
        try:
            for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines()[:8]:
                if ln.strip().upper().startswith("TITLE"):
                    title = ln.split("TITLE", 1)[1].strip().strip('"')
                    break
        except Exception:
            pass
        items.append(
            {
                "filename": p.name,
                "title": title,
                "builtin": p.name in BUILTIN_LUTS,
                **path_info(p),
            }
        )
    return {"ok": True, "count": len(items), "luts_dir": str(ldir), "luts": items}


def resolve_lut_path(lut_name_or_path: str | None) -> Path | None:
    if not lut_name_or_path or not str(lut_name_or_path).strip():
        return None
    raw = str(lut_name_or_path).strip()
    ldir = get_luts_dir()
    cand = ldir / raw
    if cand.exists():
        return cand.resolve()
    if not raw.lower().endswith(".cube") and (ldir / f"{raw}.cube").exists():
        return (ldir / f"{raw}.cube").resolve()
    direct = to_container_path(raw)
    if direct.exists():
        return direct.resolve()
    raise FileNotFoundError(f".cube LUT not found: {lut_name_or_path}")


def build_color_filter_chain(
    *,
    preset_filter: str | None = None,
    lut_path: str | None = None,
    exposure: float = 0.0,
    contrast: float = 1.0,
    saturation: float = 1.0,
    warmth: float = 0.0,
    gamma: float = 1.0,
    vignette: float = 0.0,
) -> str | None:
    """Compile preset + .cube 3D LUT + parametric sliders into a clean FFmpeg filter string."""
    parts: list[str] = []
    if preset_filter:
        parts.append(preset_filter)

    resolved_lut = resolve_lut_path(lut_path) if lut_path else None
    if resolved_lut is not None:
        parts.append(f"lut3d=file='{esc_filter_path(resolved_lut)}':interp=trilinear")

    exp = max(-0.4, min(0.4, float(exposure)))
    con = max(0.5, min(1.8, float(contrast)))
    sat = max(0.0, min(2.0, float(saturation)))
    gam = max(0.5, min(2.0, float(gamma)))
    warm = max(-0.25, min(0.25, float(warmth)))
    vig = max(0.0, min(1.0, float(vignette)))

    if abs(exp) > 1e-3 or abs(con - 1.0) > 1e-3 or abs(sat - 1.0) > 1e-3 or abs(gam - 1.0) > 1e-3:
        parts.append(f"eq=brightness={exp:.3f}:contrast={con:.3f}:saturation={sat:.3f}:gamma={gam:.3f}")

    if abs(warm) > 1e-3:
        parts.append(f"colorbalance=rm={warm:.3f}:bm={-warm:.3f}:rh={warm * 0.6:.3f}:bh={-warm * 0.6:.3f}")

    if vig > 1e-3:
        angle = 0.15 + vig * 0.45
        parts.append(f"vignette=angle={angle:.3f}")

    return ",".join(parts) if parts else None
