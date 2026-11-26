"""Multilingual ASS caption builders: verified Sinhala FM legacy & Unicode Sinhala/Tamil/English (phrase or karaoke)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

from app.paths import get_fonts_dir, path_info, resolve_system_font, to_container_path
from app.tools.sinhala_fm import unicode_to_fm

TOKEN_RE = re.compile(r"<<(EN|TAG):(.*?)>>", re.DOTALL)


def unicode_to_fmrashmee(text: str) -> str:
    """Convert Sinhala Unicode text into FMRashmee legacy glyph encoding (delegates to shared sinhala_fm engine)."""
    return unicode_to_fm(text)


FONT_CATALOG_PROFILES: dict[str, dict[str, Any]] = {
    "fmbasuru x.ttf": {
        "script": "si_fm",
        "weight": "extra_bold",
        "style_tags": ["bold", "thick", "viral_reel", "political_speech", "news_punch", "shorts"],
        "recommended_for": "Best all-round thick bold Sinhala FM caption font for viral Reels, political speeches, and energetic hooks.",
    },
    "fmganganee x.ttf": {
        "script": "si_fm",
        "weight": "bold",
        "style_tags": ["bold", "smooth", "broadcast", "podcast_interview", "documentary"],
        "recommended_for": "Smooth, clean bold Sinhala FM font ideal for podcasts, interviews, and TV explainers.",
    },
    "fmgemunu x.ttf": {
        "script": "si_fm",
        "weight": "extra_bold",
        "style_tags": ["blocky", "headline", "breaking_news", "hook_card", "poster"],
        "recommended_for": "Ultra-thick blocky poster/headline Sinhala FM font for breaking news banners and top hook cards.",
    },
    "fmderana x.ttf": {
        "script": "si_fm",
        "weight": "bold_italic",
        "style_tags": ["italic", "dynamic", "sports", "breaking_news"],
        "recommended_for": "Slanted dynamic Sinhala FM display font for fast-paced news or sports highlights.",
    },
    "fmemanee x.ttf": {
        "script": "si_fm",
        "weight": "medium_bold",
        "style_tags": ["clean", "broadcast", "educational"],
        "recommended_for": "Clean medium-bold Sinhala FM font for educational and explainer subtitles.",
    },
    "fmbindumathi x.ttf": {
        "script": "si_fm",
        "weight": "bold",
        "style_tags": ["rounded", "friendly", "lifestyle", "social"],
        "recommended_for": "Rounded bold Sinhala FM display font for friendly lifestyle and social videos.",
    },
    "fmabhaya bold.ttf": {
        "script": "si_fm",
        "weight": "bold",
        "style_tags": ["classic", "formal", "editorial"],
        "recommended_for": "Classic formal Sinhala FM serif for official statements and formal broadcasts.",
    },
    "fmmalithi x.ttf": {
        "script": "si_fm",
        "weight": "regular",
        "style_tags": ["classic", "light", "body"],
        "recommended_for": "Clean classic Sinhala FM body font.",
    },
    "fmrashmee x.ttf": {
        "script": "si_fm",
        "weight": "light",
        "style_tags": ["light", "minimal"],
        "recommended_for": "Thin classic FM font (prefer FMBasuru/FMGanganee for bold captions).",
    },
    "fmeconbld bold.ttf": {
        "script": "si_fm",
        "weight": "condensed_bold",
        "style_tags": ["condensed", "legacy"],
        "recommended_for": "Condensed bold FM font (verify sanyaka glyphs on proof before final render).",
    },
    "tharu digital run.ttf": {
        "script": "si_fm",
        "weight": "bold_brush",
        "style_tags": ["brush", "creative", "story_cinematic", "travel", "music"],
        "recommended_for": "Expressive bold brush Sinhala FM font for cinematic stories, travel reels, and dramatic quotes.",
    },
    "tharu digital nidahasa.ttf": {
        "script": "si_fm",
        "weight": "handwritten",
        "style_tags": ["handwritten", "quote_emotional", "poetry", "cinematic"],
        "recommended_for": "Handwritten calligraphic Sinhala FM font for emotional quotes, poetry, and soft storytelling.",
    },
    "abhaya libre.ttf": {
        "script": "si_unicode",
        "weight": "serif",
        "style_tags": ["unicode", "editorial", "formal"],
        "recommended_for": "Editorial Unicode Sinhala serif font.",
    },
    "segoe ui black.ttf": {
        "script": "en_latin",
        "weight": "black",
        "style_tags": ["bold", "modern", "numbers", "viral_reel", "english_reel", "clean"],
        "recommended_for": "Best clean extra-bold modern English & number font; pairs seamlessly with FMBasuru and FMGanganee.",
    },
    "arial black.ttf": {
        "script": "en_latin",
        "weight": "black",
        "style_tags": ["extra_bold", "wide", "numbers", "news_broadcast"],
        "recommended_for": "Ultra-heavy wide geometric English & number font for bold callouts.",
    },
    "impact.ttf": {
        "script": "en_latin",
        "weight": "condensed_black",
        "style_tags": ["condensed", "viral", "headline", "hook_card"],
        "recommended_for": "Condensed punchy English headline font for top hooks and high-impact shorts.",
    },
}

VIDEO_STYLE_FONT_RECIPES: dict[str, dict[str, str]] = {
    "viral_reel": {
        "si_fm": "FMBasuru x.ttf",
        "en_bold": "Segoe UI Black.ttf",
        "reason": "Ultra-thick rounded FMBasuru + Segoe UI Black numbers maximize mobile readability and punch.",
    },
    "political_speech": {
        "si_fm": "FMBasuru x.ttf",
        "en_bold": "Segoe UI Black.ttf",
        "reason": "Heavy high-contrast broadcast strokes stand out sharply over podium/stage backgrounds.",
    },
    "news_broadcast": {
        "si_fm": "FMGemunu x.ttf",
        "en_bold": "Arial Black.ttf",
        "reason": "Blocky headline-grade FMGemunu + Arial Black for breaking news and stat callouts.",
    },
    "podcast_interview": {
        "si_fm": "FMGanganee x.ttf",
        "en_bold": "Segoe UI Black.ttf",
        "reason": "Smooth, clean bold FMGanganee keeps longer dialogue comfortable to read.",
    },
    "story_cinematic": {
        "si_fm": "Tharu Digital Run.ttf",
        "en_bold": "Segoe UI Black.ttf",
        "reason": "Expressive brush calligraphy suits storytelling, travel, and montage reels.",
    },
    "quote_emotional": {
        "si_fm": "Tharu Digital Nidahasa.ttf",
        "en_bold": "Segoe UI Black.ttf",
        "reason": "Handwritten Sinhala style for quotes, tributes, and emotional moments.",
    },
    "english_reel": {
        "si_fm": "FMBasuru x.ttf",
        "en_bold": "Segoe UI Black.ttf",
        "reason": "Crisp extra-bold Segoe UI Black for modern English mobile captions.",
    },
    "headline_punch": {
        "si_fm": "FMGemunu x.ttf",
        "en_bold": "Impact.ttf",
        "reason": "Condensed Impact + blocky FMGemunu for loud hook banners.",
    },
}


def _read_ttf_family(font_path: Path) -> str:
    """Return the libass-selectable Win32 family name (preserves 'Segoe UI Black' / 'Arial Black' weights)."""
    tt = TTFont(str(font_path))
    name_tbl = tt["name"]
    n1 = name_tbl.getName(1, 3, 1, 0x409) or name_tbl.getName(1, 1, 0, 0)
    n16 = name_tbl.getName(16, 3, 1, 0x409) or name_tbl.getName(16, 1, 0, 0)
    s1 = n1.toUnicode().strip() if n1 else ""
    s16 = n16.toUnicode().strip() if n16 else ""
    # Prefer Win32 family (nameID 1) when it carries an explicit weight like 'Segoe UI Black' or 'Arial Black'
    if s1 and (not s16 or any(w in s1.lower() for w in ("black", "heavy", "extrabold", "semibold", "bold", "condensed"))):
        return s1
    return s16 or s1 or font_path.stem


def _classify_font(fp: Path) -> dict[str, Any]:
    lo = fp.name.lower()
    if lo in FONT_CATALOG_PROFILES:
        return dict(FONT_CATALOG_PROFILES[lo])
    script = "si_fm"
    try:
        tt = TTFont(str(fp))
        cmap = tt.getBestCmap() or {}
        if any(0x0D80 <= cp <= 0x0DFF for cp in cmap):
            script = "si_unicode"
        elif any(k in lo for k in ("arial", "segoe", "impact", "mont", "popp", "inter", "roboto", "bebas", "anton", "oswald")):
            script = "en_latin"
    except Exception:
        pass
    return {
        "script": script,
        "weight": "bold" if any(k in lo for k in ("bold", "black", "heavy", "basuru", "gemunu", "ganganee")) else "regular",
        "style_tags": [script],
        "recommended_for": "Custom drop-in font.",
    }


def _pick_existing_font(candidates: list[str]) -> Path | None:
    fdir = get_fonts_dir()
    if not fdir.exists():
        return None
    existing = {p.name.lower(): p for p in fdir.iterdir() if p.is_file() and p.suffix.lower() in {".ttf", ".otf", ".ttc"}}
    for cand in candidates:
        hit = existing.get(cand.lower())
        if hit is not None:
            return hit
    return None


def recommend_font_for_style(video_style: str | None = None, language: str = "si") -> dict[str, Any]:
    """Recommend the best installed Sinhala FM & English/number fonts for a given video style."""
    key = (video_style or "viral_reel").strip().lower().replace("-", "_").replace(" ", "_")
    recipe = VIDEO_STYLE_FONT_RECIPES.get(key) or VIDEO_STYLE_FONT_RECIPES["viral_reel"]
    si_fp = _pick_existing_font([recipe["si_fm"], "FMBasuru x.ttf", "FMGanganee x.ttf", "FMGemunu x.ttf", "FMRashmee x.ttf"])
    en_fp = _pick_existing_font([recipe["en_bold"], "Segoe UI Black.ttf", "Arial Black.ttf", "Impact.ttf"])
    en_family, en_sys_ttf = resolve_system_font("en")
    return {
        "video_style": key,
        "sinhala_fm_file": si_fp.name if si_fp else "FMRashmee x.ttf",
        "sinhala_fm_family": _read_ttf_family(si_fp) if si_fp else "FMRashmee",
        "english_font_file": en_fp.name if en_fp else None,
        "english_font_family": _read_ttf_family(en_fp) if en_fp else en_family,
        "english_font_path": en_fp or en_sys_ttf,
        "reason": recipe["reason"],
    }


def list_fonts() -> dict[str, Any]:
    """List drop-in custom FM/Unicode/English fonts with style metadata and smart video-style recommendations."""
    fdir = get_fonts_dir()
    custom: list[dict[str, Any]] = []
    if fdir.exists():
        for ext in ("*.ttf", "*.otf", "*.ttc"):
            for fp in sorted(fdir.glob(ext)):
                try:
                    fam = _read_ttf_family(fp)
                except Exception:
                    fam = fp.stem
                meta = _classify_font(fp)
                custom.append({"filename": fp.name, "family": fam, **meta, **path_info(fp)})

    noto_fonts: list[str] = []
    try:
        proc = subprocess.run(
            ["fc-list", ":family"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode == 0:
            families = sorted({line.split(",")[0].strip() for line in proc.stdout.splitlines() if line.strip()})
            noto_fonts = [f for f in families if any(k in f.lower() for k in ("noto", "sinhala", "tamil", "dejavu", "fm"))]
    except FileNotFoundError:
        pass

    recommendations = {
        style_key: {
            "sinhala_fm": rec["sinhala_fm_file"],
            "english_bold": rec["english_font_file"] or rec["english_font_family"],
            "reason": rec["reason"],
        }
        for style_key, rec in ((k, recommend_font_for_style(k)) for k in VIDEO_STYLE_FONT_RECIPES)
    }

    return {
        "fonts_dir": path_info(fdir),
        "custom_fonts": custom,
        "recommendations": recommendations,
        "system_font_defaults": {
            "en": resolve_system_font("en")[0],
            "si_unicode": resolve_system_font("si")[0],
            "ta_unicode": resolve_system_font("ta")[0],
        },
        "fc_list_matches": noto_fonts[:40],
    }


def _fmt_ts(sec: float) -> str:
    sec = max(0.0, float(sec))
    cs = round(sec * 100)
    h = cs // 360000
    rem = cs % 360000
    m = rem // 6000
    rem %= 6000
    s = rem // 100
    c = rem % 100
    return f"{h}:{m:02d}:{s:02d}.{c:02d}"


def _convert_mixed_ass(
    text: str,
    fm_family: str,
    fm_sz: int,
    en_family: str,
    en_sz: int,
) -> str:
    en_is_black = any(w in en_family.lower() for w in ("black", "impact", "heavy"))
    en_bold = 0 if en_is_black else 1
    out: list[str] = []
    pos = 0
    for m in TOKEN_RE.finditer(text):
        if m.start() > pos:
            chunk = text[pos : m.start()]
            out.append(r"\N".join(unicode_to_fmrashmee(ln) for ln in chunk.split("\n")))
        kind, val = m.group(1), m.group(2)
        if kind == "TAG":
            out.append(val)
        else:
            out.append(rf"{{\fn{en_family}\b{en_bold}\fs{en_sz}}}{val}{{\fn{fm_family}\b0\fs{fm_sz}}}")
        pos = m.end()
    if pos < len(text):
        chunk = text[pos:]
        out.append(r"\N".join(unicode_to_fmrashmee(ln) for ln in chunk.split("\n")))
    return "".join(out)


def _split_karaoke_word_lines(markup: str) -> tuple[list[list[str]], int]:
    """Split markup into lines of word tokens preserving <<EN:word>> wrappers while keeping multi-word EN phrases highlightable."""
    # Expand multi-word <<EN:Clean Sri Lanka>> -> <<EN:Clean>> <<EN:Sri>> <<EN:Lanka>>
    def _expand_en(m: re.Match[str]) -> str:
        words = m.group(1).split()
        return " ".join(f"<<EN:{w}>>" for w in words) if words else ""

    cleaned = re.sub(r"<<TAG:.*?>>", "", markup)
    expanded = re.sub(r"<<EN:(.*?)>>", _expand_en, cleaned)
    lines: list[list[str]] = []
    total = 0
    for raw_ln in expanded.split("\n"):
        toks = [t for t in raw_ln.split() if t]
        if toks:
            lines.append(toks)
            total += len(toks)
    return lines, total


def _build_karaoke_slices(
    raw_txt: str,
    start_s: float,
    end_s: float,
    words_meta: list[dict[str, Any]] | None,
    offset_s: float,
    is_fm: bool,
) -> list[tuple[float, float, str]]:
    """Build per-word timed markup strings with gold highlight on the active word only."""
    lines, total_words = _split_karaoke_word_lines(raw_txt)
    if total_words <= 1:
        return [(max(0.0, start_s - offset_s), max(0.0, end_s - offset_s), raw_txt)]

    spans: list[tuple[float, float]] = []
    if words_meta and len(words_meta) == total_words:
        for i, wm in enumerate(words_meta):
            ws = max(0.0, float(wm["start"]) - offset_s)
            we = float(words_meta[i + 1]["start"]) - offset_s if i + 1 < len(words_meta) else max(ws + 0.05, float(wm["end"]) - offset_s)
            spans.append((ws, max(ws + 0.04, we)))
    else:
        s0 = max(0.0, start_s - offset_s)
        e0 = max(s0 + 0.1, end_s - offset_s)
        step = (e0 - s0) / float(total_words)
        spans = [(s0 + i * step, s0 + (i + 1) * step) for i in range(total_words)]

    gold = r"{\c&H004FD5FF&}"
    white = r"{\c&H00FFFFFF&}"
    slices: list[tuple[float, float, str]] = []
    for active_idx in range(total_words):
        word_counter = 0
        rebuilt_lines: list[str] = []
        for ln_toks in lines:
            out_toks: list[str] = []
            for tok in ln_toks:
                if word_counter == active_idx:
                    if is_fm:
                        out_toks.append(f"<<TAG:{gold}>>{tok}<<TAG:{white}>>")
                    else:
                        out_toks.append(f"{gold}{tok}{white}")
                else:
                    if is_fm:
                        out_toks.append(tok)
                    else:
                        out_toks.append(tok)
                word_counter += 1
            rebuilt_lines.append(" ".join(out_toks))
        prefix = f"<<TAG:{white}>>" if is_fm else white
        slices.append((spans[active_idx][0], spans[active_idx][1], prefix + "\n".join(rebuilt_lines)))
    return slices


def _render_fm_proof(
    events: list[dict[str, Any]],
    fm_font_path: Path,
    en_font_path: Path | None,
    proof_out: Path,
) -> None:
    proof_out.parent.mkdir(parents=True, exist_ok=True)
    fm_font = ImageFont.truetype(str(fm_font_path), 34)
    en_font = ImageFont.truetype(str(en_font_path), 30) if (en_font_path and en_font_path.exists()) else ImageFont.load_default()
    lbl_font = ImageFont.load_default()

    flat_lines: list[tuple[str, str]] = []
    for idx, ev in enumerate(events, start=1):
        style = str(ev.get("style", "Main"))
        raw = str(ev["text"]).replace(r"\N", "\n")
        for sub_idx, line in enumerate(raw.split("\n"), start=1):
            flat_lines.append((f"E{idx:02d}.{sub_idx} [{style[:1]}]", line))

    cols = 2 if len(flat_lines) > 12 else 1
    rows_per_col = (len(flat_lines) + cols - 1) // cols
    row_h = 48
    col_w = 1040
    img = Image.new("RGB", (cols * col_w, max(120, rows_per_col * row_h + 40)), (16, 18, 24))
    draw = ImageDraw.Draw(img)

    for i, (lbl, raw_line) in enumerate(flat_lines):
        col = i // rows_per_col
        row = i % rows_per_col
        x = col * col_w + 18
        y = 20 + row * row_h
        draw.text((x, y + 12), lbl, fill=(120, 195, 255), font=lbl_font)
        cx = x + 125
        pos = 0
        for m in TOKEN_RE.finditer(raw_line):
            if m.start() > pos:
                si_part = unicode_to_fmrashmee(raw_line[pos : m.start()])
                draw.text((cx, y + 2), si_part, fill=(255, 255, 255), font=fm_font)
                bbox = draw.textbbox((cx, y + 2), si_part, font=fm_font)
                cx = bbox[2]
            if m.group(1) == "EN":
                val = m.group(2)
                draw.text((cx, y + 7), val, fill=(255, 215, 80), font=en_font)
                bbox = draw.textbbox((cx, y + 7), val, font=en_font)
                cx = bbox[2]
            pos = m.end()
        if pos < len(raw_line):
            si_part = unicode_to_fmrashmee(raw_line[pos:])
            draw.text((cx, y + 2), si_part, fill=(255, 255, 255), font=fm_font)

    img.save(str(proof_out))


def build_fm_captions(
    events: list[dict[str, Any]],
    out_ass: str,
    proof_png: str | None = None,
    width: int = 1920,
    height: int = 1080,
    font_file: str | None = None,
    en_font_file: str | None = None,
    font_size: int | None = None,
    margin_v: int | None = None,
    video_style: str | None = None,
    offset_s: float = 0.0,
    preset: str = "broadcast_16_9",
    mode: str = "phrase",
) -> dict[str, Any]:
    """Generate legacy Sinhala FM ASS captions ('phrase' or 'karaoke') + bold matched EN/numbers + PIL proof PNG."""
    if not events:
        raise ValueError("events list cannot be empty.")
    cap_mode = (mode or "phrase").strip().lower()
    if cap_mode not in {"phrase", "karaoke"}:
        raise ValueError(f"Unsupported caption mode {mode!r}; use 'phrase' or 'karaoke'.")

    ass_path = to_container_path(out_ass)
    ass_path.parent.mkdir(parents=True, exist_ok=True)

    rec = recommend_font_for_style(video_style)
    chosen_fm_file = font_file if font_file else rec["sinhala_fm_file"]
    f_candidate = Path(chosen_fm_file)
    if not f_candidate.is_absolute():
        f_candidate = get_fonts_dir() / chosen_fm_file
    fm_font_path = to_container_path(str(f_candidate))
    if not fm_font_path.exists():
        fallback = _pick_existing_font(["FMBasuru x.ttf", "FMGanganee x.ttf", "FMRashmee x.ttf"])
        if fallback and not font_file:
            fm_font_path = fallback
        else:
            raise FileNotFoundError(f"FM font file not found: {fm_font_path}")

    fm_family = _read_ttf_family(fm_font_path)

    # Resolve bold matched English/number font (Segoe UI Black / Arial Black / Impact before Noto Sans)
    en_ttf: Path | None = None
    if en_font_file:
        ec = Path(en_font_file)
        if not ec.is_absolute():
            ec = get_fonts_dir() / en_font_file
        ep = to_container_path(str(ec))
        if not ep.exists():
            raise FileNotFoundError(f"English/number font file not found: {ep}")
        en_ttf = ep
        en_family = _read_ttf_family(en_ttf)
    elif rec["english_font_file"]:
        en_ttf = get_fonts_dir() / rec["english_font_file"]
        en_family = rec["english_font_family"]
    else:
        en_family, en_ttf = resolve_system_font("en")

    if preset == "reel_9_16":
        main_sz = font_size or 72
        hi_sz = main_sz + 6
        top_sz = max(48, main_sz - 12)
        eff_margin_v = int(margin_v) if margin_v is not None else 420
        styles_block = (
            f"Style: Badge,{fm_family},38,&H00FFFFFF,&H004FD5FF,&HC00E1318,&HC00E1318,0,0,0,0,100,100,0,0,3,14,0,7,48,48,38,1\n"
            f"Style: Hook,{fm_family},{top_sz},&H004FD5FF,&H00FFFFFF,&H960D0606,&H960D0606,0,0,0,0,100,100,0,0,3,18,0,8,70,70,130,1\n"
            f"Style: Main,{fm_family},{main_sz},&H00FFFFFF,&H004FD5FF,&H00080808,&H90000000,0,0,0,0,100,100,0,0,1,5.5,3.0,2,65,65,{eff_margin_v},1\n"
            f"Style: Highlight,{fm_family},{hi_sz},&H004FD5FF,&H00FFFFFF,&H00080808,&H90000000,0,0,0,0,100,100,0,0,1,6.0,3.5,2,65,65,{eff_margin_v},1"
        )
    else:
        main_sz = font_size or 76
        hi_sz = main_sz + 6
        top_sz = 42
        eff_margin_v = int(margin_v) if margin_v is not None else 78
        badge_margin_r = max(140, width - 480)
        styles_block = (
            f"Style: Badge,{fm_family},38,&H00FFFFFF,&H004FD5FF,&HC00E1318,&HC00E1318,0,0,0,0,100,100,0,0,3,15,0,7,48,{badge_margin_r},38,1\n"
            f"Style: Hook,{fm_family},46,&H004FD5FF,&H00FFFFFF,&HC00E1318,&HC00E1318,0,0,0,0,100,100,0,0,3,15,0,8,80,80,44,1\n"
            f"Style: Main,{fm_family},{main_sz},&H00FFFFFF,&H004FD5FF,&H00080808,&H96000000,0,0,0,0,100,100,0,0,1,5.0,2.5,2,140,140,{eff_margin_v},1\n"
            f"Style: Highlight,{fm_family},{hi_sz},&H004FD5FF,&H00FFFFFF,&H00080808,&H96000000,0,0,0,0,100,100,0,0,1,5.5,3.0,2,140,140,{eff_margin_v},1"
        )

    size_map = {
        "Main": (main_sz, round(main_sz * 0.88)),
        "Highlight": (hi_sz, round(hi_sz * 0.88)),
        "Badge": (38 if preset != "reel_9_16" else 38, 32),
        "Hook": (top_sz, round(top_sz * 0.86)),
    }

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{styles_block}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    lines: list[str] = []
    residual: set[str] = set()
    for ev in events:
        style = str(ev.get("style", "Main"))
        if style not in size_map:
            raise ValueError(f"Unsupported style {style!r}")
        layer = int(ev.get("layer", 1 if style in {"Badge", "Hook"} else 0))
        fm_sz, en_sz = size_map[style]
        raw_txt = str(ev["text"]).replace(r"\N", "\n")

        if cap_mode == "karaoke" and style in {"Main", "Highlight"}:
            slices = _build_karaoke_slices(
                raw_txt, float(ev["start"]), float(ev["end"]), ev.get("words"), offset_s, is_fm=True
            )
            eff_style = "Main"
            fm_sz, en_sz = size_map[eff_style]
            for s_idx, (s_t, e_t, slice_markup) in enumerate(slices):
                tag = r"{\fad(60,0)}" if s_idx == 0 else (r"{\fad(0,60)}" if s_idx == len(slices) - 1 else "")
                converted = _convert_mixed_ass(slice_markup, fm_family, fm_sz, en_family, en_sz)
                plain = re.sub(r"\{[^{}]*\}", "", converted).replace(r"\N", "")
                for ch in plain:
                    if "\u0d80" <= ch <= "\u0dff":
                        residual.add(ch)
                lines.append(f"Dialogue: {layer},{_fmt_ts(s_t)},{_fmt_ts(e_t)},{eff_style},,0,0,0,,{tag}{converted}")
        else:
            tag = str(ev.get("tag", r"{\fad(250,350)}" if style in {"Badge", "Hook"} else r"{\fad(80,80)}"))
            st = _fmt_ts(float(ev["start"]) - offset_s)
            en = _fmt_ts(float(ev["end"]) - offset_s)
            converted = _convert_mixed_ass(raw_txt, fm_family, fm_sz, en_family, en_sz)
            plain = re.sub(r"\{[^{}]*\}", "", converted).replace(r"\N", "")
            for ch in plain:
                if "\u0d80" <= ch <= "\u0dff":
                    residual.add(ch)
            lines.append(f"Dialogue: {layer},{st},{en},{style},,0,0,0,,{tag}{converted}")

    if residual:
        raise ValueError(f"Unmapped Sinhala Unicode characters found: {sorted(residual)}")

    ass_path.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")

    proof_info: dict[str, str] | None = None
    if proof_png != "":
        p_path = to_container_path(proof_png) if proof_png else ass_path.parent / "verify" / f"{ass_path.stem}_proof.png"
        _render_fm_proof(events, fm_font_path, en_ttf, p_path)
        proof_info = path_info(p_path)

    return {
        "ass_file": path_info(ass_path),
        "fonts_dir": path_info(fm_font_path.parent),
        "fm_font_file": fm_font_path.name,
        "fm_font_family": fm_family,
        "en_font_file": en_ttf.name if en_ttf else None,
        "en_font_family": en_family,
        "margin_v": eff_margin_v,
        "video_style": rec["video_style"],
        "mode": cap_mode,
        "event_count": len(lines),
        "proof_png": proof_info,
    }


def build_unicode_captions(
    events: list[dict[str, Any]],
    out_ass: str,
    language: str = "si",
    width: int = 1080,
    height: int = 1920,
    font_file: str | None = None,
    font_size: int | None = None,
    margin_v: int | None = None,
    video_style: str | None = None,
    offset_s: float = 0.0,
    preset: str = "reel_9_16",
    mode: str = "phrase",
) -> dict[str, Any]:
    """Generate Unicode Sinhala/Tamil/English ASS captions ('phrase' or 'karaoke', Spacing=0 on Indic scripts)."""
    if not events:
        raise ValueError("events list cannot be empty.")
    lang = language.strip().lower()
    if lang not in {"si", "ta", "en"}:
        raise ValueError(f"Unsupported language {language!r}; expected si, ta, or en.")
    cap_mode = (mode or "phrase").strip().lower()
    if cap_mode not in {"phrase", "karaoke"}:
        raise ValueError(f"Unsupported caption mode {mode!r}; use 'phrase' or 'karaoke'.")

    ass_path = to_container_path(out_ass)
    ass_path.parent.mkdir(parents=True, exist_ok=True)
    custom_font_path: Path | None = None
    if font_file:
        fc = Path(font_file)
        if not fc.is_absolute():
            fc = get_fonts_dir() / font_file
        cp = to_container_path(str(fc))
        if not cp.exists():
            raise FileNotFoundError(f"Font file not found: {cp}")
        custom_font_path = cp
        font_family = _read_ttf_family(custom_font_path)
    elif lang == "en":
        rec = recommend_font_for_style(video_style or "english_reel", language="en")
        if rec["english_font_file"]:
            custom_font_path = get_fonts_dir() / rec["english_font_file"]
            font_family = rec["english_font_family"]
        else:
            font_family, _ = resolve_system_font(lang)
    else:
        font_family, _ = resolve_system_font(lang)

    spacing = 0
    is_black_face = any(w in font_family.lower() for w in ("black", "impact", "heavy"))
    bold_flag = 0 if is_black_face else -1

    if preset == "reel_9_16":
        main_sz = font_size or (54 if lang in {"si", "ta"} else 64)
        hi_sz = main_sz + 6
        hook_sz = max(44, main_sz - 6)
        eff_margin_v = int(margin_v) if margin_v is not None else 420
        styles_block = (
            f"Style: Hook,{font_family},{hook_sz},&H004FD5FF,&H00FFFFFF,&H960D0606,&H960D0606,{bold_flag},0,0,0,100,100,{spacing},0,3,18,0,8,70,70,130,1\n"
            f"Style: Badge,{font_family},34,&H00FFFFFF,&H004FD5FF,&HC00E1318,&HC00E1318,{bold_flag},0,0,0,100,100,{spacing},0,3,14,0,7,48,48,38,1\n"
            f"Style: Main,{font_family},{main_sz},&H00FFFFFF,&H004FD5FF,&H00080808,&H90000000,{bold_flag},0,0,0,100,100,{spacing},0,1,5.5,3.0,2,65,65,{eff_margin_v},1\n"
            f"Style: Highlight,{font_family},{hi_sz},&H004FD5FF,&H00FFFFFF,&H00080808,&H90000000,{bold_flag},0,0,0,100,100,{spacing},0,1,6.0,3.5,2,65,65,{eff_margin_v},1"
        )
    else:
        main_sz = font_size or 56
        hi_sz = main_sz + 6
        hook_sz = 40
        eff_margin_v = int(margin_v) if margin_v is not None else 78
        badge_margin_r = max(140, width - 520)
        styles_block = (
            f"Style: Hook,{font_family},{hook_sz},&H004FD5FF,&H00FFFFFF,&HC00E1318,&HC00E1318,{bold_flag},0,0,0,100,100,{spacing},0,3,15,0,8,80,80,44,1\n"
            f"Style: Badge,{font_family},32,&H00FFFFFF,&H004FD5FF,&HC00E1318,&HC00E1318,{bold_flag},0,0,0,100,100,{spacing},0,3,15,0,7,48,{badge_margin_r},38,1\n"
            f"Style: Main,{font_family},{main_sz},&H00FFFFFF,&H004FD5FF,&H00080808,&H96000000,{bold_flag},0,0,0,100,100,{spacing},0,1,5.0,2.5,2,140,140,{eff_margin_v},1\n"
            f"Style: Highlight,{font_family},{hi_sz},&H004FD5FF,&H00FFFFFF,&H00080808,&H96000000,{bold_flag},0,0,0,100,100,{spacing},0,1,5.5,3.0,2,140,140,{eff_margin_v},1"
        )

    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
{styles_block}

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""

    lines: list[str] = []
    for ev in events:
        style = str(ev.get("style", "Main"))
        layer = int(ev.get("layer", 1 if style in {"Badge", "Hook"} else 0))
        raw_txt = str(ev["text"]).replace(r"\N", "\n")

        if cap_mode == "karaoke" and style in {"Main", "Highlight"}:
            slices = _build_karaoke_slices(
                raw_txt, float(ev["start"]), float(ev["end"]), ev.get("words"), offset_s, is_fm=False
            )
            for s_idx, (s_t, e_t, slice_txt) in enumerate(slices):
                tag = r"{\fad(60,0)}" if s_idx == 0 else (r"{\fad(0,60)}" if s_idx == len(slices) - 1 else "")
                txt = slice_txt.replace("\n", r"\N")
                lines.append(f"Dialogue: {layer},{_fmt_ts(s_t)},{_fmt_ts(e_t)},Main,,0,0,0,,{tag}{txt}")
        else:
            tag = str(ev.get("tag", r"{\fad(250,350)}" if style in {"Badge", "Hook"} else r"{\fad(80,80)}"))
            st = _fmt_ts(float(ev["start"]) - offset_s)
            en = _fmt_ts(float(ev["end"]) - offset_s)
            txt = raw_txt.replace("\n", r"\N")
            lines.append(f"Dialogue: {layer},{st},{en},{style},,0,0,0,,{tag}{txt}")

    ass_path.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
    return {
        "ass_file": path_info(ass_path),
        "fonts_dir": path_info(custom_font_path.parent) if custom_font_path else None,
        "font_file": custom_font_path.name if custom_font_path else None,
        "language": lang,
        "font_family": font_family,
        "margin_v": eff_margin_v,
        "spacing": spacing,
        "mode": cap_mode,
        "event_count": len(lines),
    }
