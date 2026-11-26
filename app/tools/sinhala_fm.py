"""Shared Sri Lankan Sinhala Unicode -> FM Legacy Font Engine (FMRashmee, FMGanganee, FMAbhaya, etc.).

Supports:
- Verified ispili (ි/ී), papili (ු/ූ), kombuwa (ෙ/ේ/ො/ෝ/ෞ), rakaranshaya (්‍ර), yansaya (්‍ය),
  rephaya (ර්), sanyaka (ඟ/ඳ/ඬ/ඹ), and joined ligatures (ඩි/ඩී/ඩ්, ටි/ටී/ට්, බි/බී/බ්, ජි/ජී/ජ්,
  චි/චී/ච්, ව්/වි/වී, රි/රී, ලු/ලූ, දි/දී/දු/දූ, ඳි/ඳී/ඳු, ඬ/ඬ්/ඬි/ඬී/ඬු/ඬූ, ඹ්/ඹි/ඹී, ක්ෂ).
- Mixed Sinhala + English/Number/Symbol HTML formatter (`<span class="va-fm">` + `<span class="va-en">`)
  so English words, numbers, and `%` / `Rs.` / `|` never render as garbled FM Sinhala glyphs.
- Live `@font-face` CSS generation (HTTP `/api/fonts/file/...` for browser preview, base64 data URI for Playwright).
- PIL visual glyph proof rendering for AI verification.
"""

from __future__ import annotations

import base64
import html
import re
from pathlib import Path
from typing import Any
from urllib.parse import quote

from PIL import Image, ImageDraw, ImageFont

from app.paths import get_fonts_dir, path_info, resolve_system_font, to_container_path

SINHALA_CHAR_RE = re.compile(r"[\u0D80-\u0DFF]")
# Match contiguous Sinhala word runs (Sinhala Unicode + ZWJ/ZWNJ + spaces between Sinhala words)
SINHALA_RUN_RE = re.compile(r"([\u0D80-\u0DFF][\u0D80-\u0DFF\u200c\u200d]*(?:[ \t]+[\u0D80-\u0DFF][\u0D80-\u0DFF\u200c\u200d]*)*)")


def contains_sinhala(text: str | None) -> bool:
    return bool(text and SINHALA_CHAR_RE.search(text))


def unicode_to_fm(text: str) -> str:
    """Convert Sinhala Unicode text into standard FM legacy glyph encoding (verified against FMRashmee x.ttf)."""
    if not text:
        return text

    t = text.replace("\u200b", "").replace("—", "-")
    t = (
        t.replace(",", '"')
        .replace(".", "\xa1")
        .replace("?", "@")
        .replace("!", "\xe6")
        .replace("'", "z")
    )

    # 1. Multi-modifier combinations (kombuwa + yansaya / rakaranshaya / double-kombuwa)
    replacements = [
        ("ත්‍රෛ", "ff;%"), ("ශෛ", "ffY"), ("චෛ", "ffp"), ("ජෛ", "ffc"),
        ("කෛ", "ffl"), ("මෛ", "ffu"), ("පෛ", "ffm"), ("දෛ", "ffo"),
        ("තෛ", "ff;"), ("නෛ", "ffk"), ("ධෛ", "ffO"), ("වෛ", "ffj"),
        ("ප්‍රෞ", "fm%!"),
        ("ෂ්‍යෝ", "fIHda"), ("ඡ්‍යෝ", "fPHda"), ("ඪ්‍යෝ", "fVHda"), ("ඝ්‍යෝ", "f>Hda"),
        ("ඛ්‍යෝ", "fLHda"), ("ළ්‍යෝ", "f<Hda"), ("ඵ්‍යෝ", "fMHda"), ("ඨ්‍යෝ", "fGHda"),
        ("ශ්‍යෝ", "fYHda"), ("ක්‍ෂ්‍යෝ", "f\xcbHda"), ("ක්ෂ්‍යෝ", "f\xcbHda"), ("බ්‍යෝ", "fnHda"), ("ච්‍යෝ", "fpHda"),
        ("ඩ්‍යෝ", "fvHda"), ("ෆ්‍යෝ", "f*Hda"), ("ග්‍යෝ", "f.Hda"), ("ජ්‍යෝ", "fcHda"),
        ("ක්‍යෝ", "flHda"), ("ල්‍යෝ", "f,Hda"), ("ම්‍යෝ", "fuHda"), ("න්‍යෝ", "fkHda"),
        ("ප්‍යෝ", "fmHda"), ("ද්‍යෝ", "foHda"), ("ස්‍යෝ", "fiHda"), ("ට්‍යෝ", "fgHda"),
        ("ව්‍යෝ", "fjHda"), ("ත්‍යෝ", "f;Hda"), ("භ්‍යෝ", "fNHda"), ("ධ්‍යෝ", "fOHda"),
        ("ථ්‍යෝ", "f:Hda"),
        ("ෂ්‍යො", "fIHd"), ("ශ්‍යො", "fYHd"), ("ඛ්‍යො", "fLHd"), ("ක්‍ෂ්‍යො", "f\xcbHd"), ("ක්ෂ්‍යො", "f\xcbHd"),
        ("බ්‍යො", "fnHd"), ("ව්‍යො", "fjHd"), ("ඩ්‍යො", "fvHd"), ("ෆ්‍යො", "f*Hd"),
        ("ග්‍යො", "f.Hd"), ("ජ්‍යො", "fcHd"), ("ක්‍යො", "flHd"), ("ම්‍යො", "fuHd"),
        ("ප්‍යො", "fmHd"), ("ද්‍යො", "foHd"), ("ස්‍යො", "fiHd"), ("ට්‍යො", "fgHd"),
        ("ත්‍යො", "f;Hd"), ("භ්‍යො", "fNHd"), ("ධ්‍යො", "fOHd"), ("ථ්‍යො", "f:Hd"),
        ("ෂ්‍යෙ", "fIH"), ("ඡ්‍යෙ", "fPH"), ("ළ්‍යෙ", "f<H"), ("ණ්‍යෙ", "fKH"),
        ("ච්‍යෙ", "fpH"), ("ල්‍යෙ", "f,H"), ("න්‍යෙ", "fkH"), ("ශ්‍යෙ", "fYH"),
        ("ඛ්‍යෙ", "fLH"), ("ක්‍ෂ්‍යෙ", "f\xcbH"), ("ක්ෂ්‍යෙ", "f\xcbH"), ("බ්‍යෙ", "fnH"), ("ඩ්‍යෙ", "fvH"),
        ("ෆ්‍යෙ", "f*H"), ("ග්‍යෙ", "f.H"), ("ජ්‍යෙ", "fcH"), ("ක්‍යෙ", "flH"),
        ("ම්‍යෙ", "fuH"), ("ප්‍යෙ", "fmH"), ("ද්‍යෙ", "foH"), ("ස්‍යෙ", "fiH"),
        ("ට්‍යෙ", "fgH"), ("ව්‍යෙ", "fjH"), ("ත්‍යෙ", "f;H"), ("භ්‍යෙ", "fNH"),
        ("ධ්‍යෙ", "fOH"), ("ථ්‍යෙ", "f:H"),
        ("ෂ්‍රෝ", "fI%da"), ("ඝ්‍රෝ", "f>%da"), ("ශ්‍රෝ", "fY%da"), ("ක්‍ෂ්‍රෝ", "f\xcb%da"), ("ක්ෂ්‍රෝ", "f\xcb%da"),
        ("බ්‍රෝ", "fn%da"), ("ඩ්‍රෝ", "fv%da"), ("ෆ්‍රෝ", "f*%da"), ("ග්‍රෝ", "f.%da"),
        ("ක්‍රෝ", "fl%da"), ("ම්‍රෝ", "fu%da"), ("ප්‍රෝ", "fm%da"), ("ද්‍රෝ", "fo%da"),
        ("ස්‍රෝ", "fi%da"), ("ට්‍රෝ", "fg%da"), ("ච්‍රෝ", "fp%da"), ("ත්‍රෝ", "f;%da"),
        ("භ්‍රෝ", "fN%da"), ("ධ්‍රෝ", "fO%da"),
        ("ෂ්‍රො", "fI%d"), ("ඝ්‍රො", "f>%d"), ("ශ්‍රො", "fY%d"), ("ක්‍ෂ්‍රො", "f\xcb%d"), ("ක්ෂ්‍රො", "f\xcb%d"),
        ("බ්‍රො", "fn%d"), ("ඩ්‍රො", "fv%d"), ("ෆ්‍රො", "f*%d"), ("ග්‍රො", "f.%d"),
        ("ක්‍රො", "fl%d"), ("ම්‍රො", "fu%d"), ("ප්‍රො", "fm%d"), ("ද්‍රො", "fo%d"),
        ("ස්‍රො", "fi%d"), ("ට්‍රො", "fg%d"), ("ච්‍රො", "fp%d"), ("ත්‍රො", "f;%d"),
        ("භ්‍රො", "fN%d"), ("ධ්‍රො", "fO%d"),
        ("ෂ්‍රේ", "fI%a"), ("ඝ්‍රේ", "f>%a"), ("ශ්‍රේ", "fY%a"), ("ක්‍ෂ්‍රේ", "f\xcb%a"), ("ක්ෂ්‍රේ", "f\xcb%a"),
        ("බ්‍රේ", "fn%a"), ("ඩ්‍රේ", "fv%a"), ("ෆ්‍රේ", "f*%a"), ("ග්‍රේ", "f.%a"),
        ("ක්‍රේ", "fl%a"), ("ම්‍රේ", "fu%a"), ("ප්‍රේ", "fm%a"), ("ද්‍රේ", "fo%a"),
        ("ස්‍රේ", "fi%a"), ("ට්‍රේ", "fg%a"), ("ච්‍රේ", "fp%a"), ("ත්‍රේ", "f;%a"),
        ("භ්‍රේ", "fN%a"), ("ධ්‍රේ", "fO%a"),
        ("ෂ්‍රෙ", "fI%"), ("ඝ්‍රෙ", "f>%"), ("ශ්‍රෙ", "fY%"), ("ක්‍ෂ්‍රෙ", "f\xcb%"), ("ක්ෂ්‍රෙ", "f\xcb%"),
        ("බ්‍රෙ", "fn%"), ("ඩ්‍රෙ", "fv%"), ("ෆ්‍රෙ", "f*%"), ("ග්‍රෙ", "f.%"),
        ("ක්‍රෙ", "fl%"), ("ම්‍රෙ", "fu%"), ("ප්‍රෙ", "fm%"), ("ද්‍රෙ", "fo%"),
        ("ස්‍රෙ", "fi%"), ("ට්‍රෙ", "fg%"), ("ච්‍රෙ", "fp%"), ("ත්‍රෙ", "f;%"),
        ("භ්‍රෙ", "fN%"), ("ධ්‍රෙ", "fO%"),
        # ක්ෂ / ක්‍ෂ with kombuwa vowels
        ("ක්‍ෂෞ", "f\xcb!"), ("ක්ෂෞ", "f\xcb!"),
        ("ක්‍ෂෝ", "f\xcbda"), ("ක්ෂෝ", "f\xcbda"),
        ("ක්‍ෂො", "f\xcbd"), ("ක්ෂො", "f\xcbd"),
        ("ක්‍ෂේ", "f\xcba"), ("ක්ෂේ", "f\xcba"),
        ("ක්‍ෂෙ", "f\xcb"), ("ක්ෂෙ", "f\xcb"),
    ]
    for src, dst in replacements:
        t = t.replace(src, dst)

    # 2. Conjuncts, rakaranshaya (්‍ර), yansaya (්‍ය), rephaya (ර්) MUST run BEFORE single-consonant ispili (රි/රී/වි)
    special_forms = [
        ("ක්‍ෂ", "\xcb"),
        ("ක්ෂ", "\xcb"),
        ("ර්\u200d", "\xbe"),
        ("ර්", "\xbe"),
        ("ශ්‍රී", "Y%S"), ("ශ්‍රි", "Y%s"),
        ("ක්‍ර", "l%"), ("ග්‍ර", ".%"), ("ප්‍ර", "m%"), ("බ්‍ර", "n%"),
        ("ද්‍ර", "o%"), ("ත්‍ර", ";%"), ("ශ්‍ර", "Y%"), ("ස්‍ර", "i%"),
        ("ම්‍ර", "u%"), ("ව්‍ර", "j%"), ("ඩ්‍ර", "v%"), ("ට්‍ර", "g%"),
        ("ෆ්‍ර", "*%"), ("භ්‍ර", "N%"), ("ධ්‍ර", "O%"), ("ඛ්‍ර", "L%"),
        ("ඝ්‍ර", ">%"),
        ("්‍ය", "H"), ("්‍ර", "%"),
        # Joined top-ispili / al-lakuna forms verified directly in FMRashmee x.ttf
        ("මේ", "f\xef"), ("මී", "\xf3"), ("මි", "\xf1"), ("ම්", "\xef"),
        ("වී", "\xf9"), ("වි", "\xfa"), ("ව්", "\xf5"),
        ("ඩී", "\xe4"), ("ඩි", "\xe3"), ("ඩ්", "\xe2"),
        ("ටී", "\xe1"), ("ටි", "\xe0"), ("ට්", "\xdc"),
        ("බී", "\xee"), ("බි", "\xed"), ("බ්", "\xec"),
        ("චී", "\xd2"), ("චි", "\xd1"), ("ච්", "\xc9"),
        ("ජී", "\xd4"), ("ජි", "\xc2"), ("ජ්", "\xca"),
        ("ඹී", "\xf6"), ("ඹි", "\xf4"), ("ඹ්", "\xf2"),
        ("රී", "\xdf"), ("රි", "\xcd"),
        ("ඬූ", "\xfc"), ("ඬු", "\xfb"), ("ඬී", "\xb0"), ("ඬි", "\xaf"), ("ඬ්", "\xe5"),
        ("ඳී", "\xa3"), ("ඳි", "\xa2"), ("ඳු", "\xf7"), ("ඳූ", "|Q"),
        ("දී", "\xa7"), ("දි", "\xc8"), ("දු", "\xf8"), ("දූ", "\xa5"),
        ("ලූ", "\xc6"), ("ලු", "\xa8"),
        # Special papili / kombuwa-rayanna forms
        ("රැ", "r="), ("රෑ", "r+"),
        ("රු", "re"), ("රූ", "rE"),
        ("ළු", "<q"), ("ළූ", "<Q"),
        ("දැ", "oe"), ("දෑ", "oE"), ("දෘ", "oD"),
        ("ඳැ", "|e"), ("ඳෑ", "|E"),
        ("කු", "l="), ("කූ", "l+"),
        ("ගු", ".="), ("ගූ", ".+"),
        ("ඟු", "\xd5="), ("ඟූ", "\xd5+"),
        ("තු", ";="), ("තූ", ";+"),
        ("භු", "N="), ("භූ", "N+"),
        ("ශු", "Y="), ("ශූ", "Y+"),
    ]
    for src, dst in special_forms:
        t = t.replace(src, dst)

    t = t.replace("\u200d", "")

    consonant_map = [
        ("ඥ", "{"), ("ඤ", "["), ("ඛ", "L"), ("ඝ", ">"), ("ඟ", "\xd5"),
        ("ච", "p"), ("ඡ", "P"), ("ජ", "c"), ("ඣ", "CO"), ("ඦ", "fc"),
        ("ට", "g"), ("ඨ", "G"), ("ඩ", "v"), ("ඪ", "V"), ("ණ", "K"),
        ("ඬ", "\xae"), ("ත", ";"), ("ථ", ":"), ("ද", "o"), ("ධ", "O"),
        ("න", "k"), ("ඳ", "|"), ("ප", "m"), ("ඵ", "M"), ("බ", "n"),
        ("භ", "N"), ("ම", "u"), ("ඹ", "U"), ("ය", "h"), ("ර", "r"),
        ("ල", ","), ("ව", "j"), ("ශ", "Y"), ("ෂ", "I"), ("ස", "i"),
        ("හ", "y"), ("ළ", "<"), ("ෆ", "*"), ("ක", "l"), ("ග", "."),
    ]

    for uni_c, fm_c in consonant_map:
        t = t.replace(uni_c + "ෞ", "f" + fm_c + "!")
        t = t.replace(uni_c + "ෝ", "f" + fm_c + "da")
        t = t.replace(uni_c + "ො", "f" + fm_c + "d")
        t = t.replace(uni_c + "ේ", "f" + fm_c + "a")
        t = t.replace(uni_c + "ෙ", "f" + fm_c)

    for uni_c, fm_c in consonant_map:
        t = t.replace(uni_c, fm_c)

    vowels_and_pillam = [
        ("අ", "w"), ("ආ", "wd"), ("ඇ", "we"), ("ඈ", "wE"),
        ("ඉ", "b"), ("ඊ", "B"), ("උ", "W"), ("ඌ", "W!"),
        ("එ", "t"), ("ඒ", "ta"), ("ඓ", "ft"), ("ඔ", "T"),
        ("ඕ", "Ta"), ("ඖ", "T!"), ("ඍ", "D"),
        ("ං", "x"), ("ඃ", "H"), ("්", "a"), ("ා", "d"),
        ("ැ", "e"), ("ෑ", "E"), ("ි", "s"), ("ී", "S"),
        ("ු", "q"), ("ූ", "Q"), ("ෘ", "D"), ("ෲ", "DD"), ("ෟ", "!"),
    ]
    for src, dst in vowels_and_pillam:
        t = t.replace(src, dst)

    return t


def format_fm_html(text: str) -> str:
    """Convert mixed Sinhala + English/number/symbol text into safe HTML spans.

    Sinhala runs are converted via `unicode_to_fm` inside `<span class="va-fm">...</span>`,
    while English words, numbers, punctuation (`%`, `|`, `Rs.`, `+34%`), and emojis remain
    crisp inside `<span class="va-en">...</span>`.
    """
    raw = str(text if text is not None else "")
    if not raw or not contains_sinhala(raw):
        return html.escape(raw)

    parts: list[str] = []
    pos = 0
    for m in SINHALA_RUN_RE.finditer(raw):
        if m.start() > pos:
            en_chunk = raw[pos : m.start()]
            parts.append(f'<span class="va-en">{html.escape(en_chunk)}</span>')
        si_chunk = m.group(1)
        fm_encoded = unicode_to_fm(si_chunk)
        parts.append(f'<span class="va-fm">{html.escape(fm_encoded)}</span>')
        pos = m.end()
    if pos < len(raw):
        parts.append(f'<span class="va-en">{html.escape(raw[pos:])}</span>')
    return "".join(parts)


def resolve_fm_font_path(font_filename: str | None = None) -> Path | None:
    """Resolve an FM .ttf/.otf font file from the workspace fonts directory."""
    fdir = get_fonts_dir()
    if not fdir.exists():
        return None
    if font_filename:
        cand = (fdir / Path(font_filename).name).resolve()
        if fdir.resolve() in cand.parents and cand.is_file():
            return cand
        # Case-insensitive fallback match
        target = Path(font_filename).name.lower()
        for fp in sorted(fdir.iterdir()):
            if fp.is_file() and fp.name.lower() == target:
                return fp
    for default_name in ("FMBasuru x.ttf", "FMGanganee x.ttf", "FMGemunu x.ttf", "FMRashmee x.ttf", "FMAbhaya Bold.ttf"):
        fp = fdir / default_name
        if fp.is_file():
            return fp
    for ext in ("*.ttf", "*.otf"):
        found = sorted(fdir.glob(ext))
        if found:
            return found[0]
    return None


_FONT_B64_CACHE: dict[tuple[str, float], str] = {}


def build_fm_font_face_css(font_filename: str | None = None, *, embed_base64: bool = True) -> str:
    """Build @font-face CSS binding `'VA_FM_FONT'` to the selected FM font (.ttf/.otf).

    Defaults to cached base64 data URI so opaque-origin sandboxed iframes AND offline Playwright
    Chromium both load FM fonts identically with zero CORS or network failures.
    """
    fp = resolve_fm_font_path(font_filename)
    if fp is None:
        return ""
    fmt = "opentype" if fp.suffix.lower() == ".otf" else "truetype"
    mime = "font/otf" if fp.suffix.lower() == ".otf" else "font/ttf"
    if embed_base64:
        key = (str(fp), fp.stat().st_mtime)
        b64 = _FONT_B64_CACHE.get(key)
        if b64 is None:
            b64 = base64.b64encode(fp.read_bytes()).decode("ascii")
            _FONT_B64_CACHE[key] = b64
        src_url = f"data:{mime};base64,{b64}"
    else:
        src_url = f"/api/fonts/file/{quote(fp.name)}"
    return (
        "@font-face {\n"
        "  font-family: 'VA_FM_FONT';\n"
        f"  src: url('{src_url}') format('{fmt}');\n"
        "  font-weight: 100 900;\n"
        "  font-style: normal;\n"
        "  font-display: block;\n"
        "}\n"
        ".va-fm { font-family: 'VA_FM_FONT', var(--va-font-si), sans-serif !important; font-weight: 400 !important; letter-spacing: 0 !important; }\n"
        ".va-en { font-family: var(--va-font-en), system-ui, sans-serif; }\n"
    )


def render_fm_proof(
    text: str,
    out_png: str,
    *,
    font_filename: str | None = None,
    font_size: int = 56,
) -> dict[str, Any]:
    """Render a side-by-side / stacked visual PIL proof PNG (Unicode reference vs FM font glyphs)."""
    fp = resolve_fm_font_path(font_filename)
    if fp is None:
        raise FileNotFoundError(f"No FM .ttf/.otf font found in {get_fonts_dir()}")

    out_file = to_container_path(out_png)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    fm_font = ImageFont.truetype(str(fp), int(font_size))
    en_font = ImageFont.truetype(resolve_system_font("en")[1], max(18, int(font_size * 0.72)))
    uni_font = ImageFont.truetype(resolve_system_font("si")[1], max(20, int(font_size * 0.56)))

    lines = [ln for ln in (text or "").splitlines() if ln.strip()] or [text or ""]
    w = 1280
    row_h = int(font_size * 2.2) + 28
    h = max(200, 64 + len(lines) * row_h)

    im = Image.new("RGB", (w, h), (11, 17, 32))
    dr = ImageDraw.Draw(im)
    dr.text((28, 16), f"FM Font Proof: {fp.name} (Top: Unicode Ref | Bottom: FM Mixed Render)", font=ImageFont.truetype(resolve_system_font("en")[1], 18), fill=(148, 163, 184))

    y = 58
    for ln in lines:
        dr.text((28, y), ln, font=uni_font, fill=(148, 163, 184))
        x = 28
        y_fm = y + int(font_size * 0.78)
        pos = 0
        for m in SINHALA_RUN_RE.finditer(ln):
            if m.start() > pos:
                seg = ln[pos : m.start()]
                dr.text((x, y_fm + int(font_size * 0.14)), seg, font=en_font, fill=(56, 189, 248))
                x += int(dr.textlength(seg, font=en_font))
            fm_seg = unicode_to_fm(m.group(1))
            dr.text((x, y_fm), fm_seg, font=fm_font, fill=(245, 176, 65))
            x += int(dr.textlength(fm_seg, font=fm_font))
            pos = m.end()
        if pos < len(ln):
            seg = ln[pos:]
            dr.text((x, y_fm + int(font_size * 0.14)), seg, font=en_font, fill=(56, 189, 248))
        y += row_h

    im.save(str(out_file))
    return {
        "ok": True,
        "font_used": fp.name,
        "proof_png": path_info(out_file),
    }


def convert_sinhala_fm_tool(
    text: str,
    font_filename: str | None = None,
    proof_png: str | None = None,
) -> dict[str, Any]:
    """MCP helper: convert Sinhala Unicode text into verified FM text + safe mixed HTML + optional proof PNG."""
    fp = resolve_fm_font_path(font_filename)
    res: dict[str, Any] = {
        "ok": True,
        "input_unicode": text,
        "has_sinhala": contains_sinhala(text),
        "fm_encoded_pure": unicode_to_fm(text),
        "fm_html_mixed": format_fm_html(text),
        "font_filename": fp.name if fp else None,
        "usage_rule": (
            "In HTML/3D templates, pass normal Sinhala Unicode — AgentCut automatically converts Sinhala runs "
            "to <span class='va-fm'>FM glyphs</span> while keeping English/numbers/symbols in <span class='va-en'>. "
            "In ASS captions (`captions_build_fm`), wrap English/numbers/symbols in <<EN:...>>."
        ),
    }
    if proof_png:
        proof = render_fm_proof(text, proof_png, font_filename=fp.name if fp else font_filename)
        res["proof_png"] = proof["proof_png"]
    return res
