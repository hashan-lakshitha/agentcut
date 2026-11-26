"""Multilingual ASS caption builders: verified Sinhala FM legacy & Unicode Sinhala/Tamil/English (phrase or karaoke)."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

from app.paths import get_fonts_dir, path_info, resolve_system_font, to_container_path

TOKEN_RE = re.compile(r"<<(EN|TAG):(.*?)>>", re.DOTALL)


def unicode_to_fmrashmee(text: str) -> str:
    """Convert Sinhala Unicode text into FMRashmee legacy glyph encoding."""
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

    replacements = [
        ("ත්‍රෛ", "ff;%"), ("ශෛ", "ffY"), ("චෛ", "ffp"), ("ජෛ", "ffc"),
        ("කෛ", "ffl"), ("මෛ", "ffu"), ("පෛ", "ffm"), ("දෛ", "ffo"),
        ("තෛ", "ff;"), ("නෛ", "ffk"), ("ධෛ", "ffO"), ("වෛ", "ffj"),
        ("ප්‍රෞ", "fm%!"),
        ("ෂ්‍යෝ", "fIHda"), ("ඡ්‍යෝ", "fPHda"), ("ඪ්‍යෝ", "fVHda"), ("ඝ්‍යෝ", "f>Hda"),
        ("ඛ්‍යෝ", "fLHda"), ("ළ්‍යෝ", "f<Hda"), ("ඵ්‍යෝ", "fMHda"), ("ඨ්‍යෝ", "fGHda"),
        ("ශ්‍යෝ", "fYHda"), ("ක්‍ෂ්‍යෝ", "fÌHda"), ("බ්‍යෝ", "fnHda"), ("ච්‍යෝ", "fpHda"),
        ("ඩ්‍යෝ", "fvHda"), ("ෆ්‍යෝ", "f*Hda"), ("ග්‍යෝ", "f.Hda"), ("ජ්‍යෝ", "fcHda"),
        ("ක්‍යෝ", "flHda"), ("ල්‍යෝ", "f,Hda"), ("ම්‍යෝ", "fuHda"), ("න්‍යෝ", "fkHda"),
        ("ප්‍යෝ", "fmHda"), ("ද්‍යෝ", "foHda"), ("ස්‍යෝ", "fiHda"), ("ට්‍යෝ", "fgHda"),
        ("ව්‍යෝ", "fjHda"), ("ත්‍යෝ", "f;Hda"), ("භ්‍යෝ", "fNHda"), ("ධ්‍යෝ", "fOHda"),
        ("ථ්‍යෝ", "f:Hda"),
        ("ෂ්‍යො", "fIHd"), ("ශ්‍යො", "fYHd"), ("ඛ්‍යො", "fLHd"), ("ක්‍ෂ්‍යො", "fÌHd"),
        ("බ්‍යො", "fnHd"), ("ව්‍යො", "fjHd"), ("ඩ්‍යො", "fvHd"), ("ෆ්‍යො", "f*Hd"),
        ("ග්‍යො", "f.Hd"), ("ජ්‍යො", "fcHd"), ("ක්‍යො", "flHd"), ("ම්‍යො", "fuHd"),
        ("ප්‍යො", "fmHd"), ("ද්‍යො", "foHd"), ("ස්‍යො", "fiHd"), ("ට්‍යො", "fgHd"),
        ("ත්‍යො", "f;Hd"), ("භ්‍යො", "fNHd"), ("ධ්‍යො", "fOHd"), ("ථ්‍යො", "f:Hd"),
        ("ෂ්‍යෙ", "fIH"), ("ඡ්‍යෙ", "fPH"), ("ළ්‍යෙ", "f<H"), ("ණ්‍යෙ", "fKH"),
        ("ච්‍යෙ", "fpH"), ("ල්‍යෙ", "f,H"), ("න්‍යෙ", "fkH"), ("ශ්‍යෙ", "fYH"),
        ("ඛ්‍යෙ", "fLH"), ("ක්‍ෂ්‍යෙ", "fÌH"), ("බ්‍යෙ", "fnH"), ("ඩ්‍යෙ", "fvH"),
        ("ෆ්‍යෙ", "f*H"), ("ග්‍යෙ", "f.H"), ("ජ්‍යෙ", "fcH"), ("ක්‍යෙ", "flH"),
        ("ම්‍යෙ", "fuH"), ("ප්‍යෙ", "fmH"), ("ද්‍යෙ", "foH"), ("ස්‍යෙ", "fiH"),
        ("ට්‍යෙ", "fgH"), ("ව්‍යෙ", "fjH"), ("ත්‍යෙ", "f;H"), ("භ්‍යෙ", "fNH"),
        ("ධ්‍යෙ", "fOH"), ("ථ්‍යෙ", "f:H"),
        ("ෂ්‍රෝ", "fI%da"), ("ඝ්‍රෝ", "f>%da"), ("ශ්‍රෝ", "fY%da"), ("ක්‍ෂ්‍රෝ", "fÌ%da"),
        ("බ්‍රෝ", "fn%da"), ("ඩ්‍රෝ", "fv%da"), ("ෆ්‍රෝ", "f*%da"), ("ග්‍රෝ", "f.%da"),
        ("ක්‍රෝ", "fl%da"), ("ම්‍රෝ", "fu%da"), ("ප්‍රෝ", "fm%da"), ("ද්‍රෝ", "fo%da"),
        ("ස්‍රෝ", "fi%da"), ("ට්‍රෝ", "fg%da"), ("ච්‍රෝ", "fp%da"), ("ත්‍රෝ", "f;%da"),
        ("භ්‍රෝ", "fN%da"), ("ධ්‍රෝ", "fO%da"),
        ("ෂ්‍රො", "fI%d"), ("ඝ්‍රො", "f>%d"), ("ශ්‍රො", "fY%d"), ("ක්‍ෂ්‍රො", "fÌ%d"),
        ("බ්‍රො", "fn%d"), ("ඩ්‍රො", "fv%d"), ("ෆ්‍රො", "f*%d"), ("ග්‍රො", "f.%d"),
        ("ක්‍රො", "fl%d"), ("ම්‍රො", "fu%d"), ("ප්‍රො", "fm%d"), ("ද්‍රො", "fo%d"),
        ("ස්‍රො", "fi%d"), ("ට්‍රො", "fg%d"), ("ච්‍රො", "fp%d"), ("ත්‍රො", "f;%d"),
        ("භ්‍රො", "fN%d"), ("ධ්‍රො", "fO%d"),
        ("ෂ්‍රේ", "fI%a"), ("ඝ්‍රේ", "f>%a"), ("ශ්‍රේ", "fY%a"), ("ක්‍ෂ්‍රේ", "fË%a"),
        ("බ්‍රේ", "fn%a"), ("ඩ්‍රේ", "fv%a"), ("ෆ්‍රේ", "f*%a"), ("ග්‍රේ", "f.%a"),
        ("ක්‍රේ", "fl%a"), ("ම්‍රේ", "fu%a"), ("ප්‍රේ", "fm%a"), ("ද්‍රේ", "fo%a"),
        ("ස්‍රේ", "fi%a"), ("ට්‍රේ", "fg%a"), ("ච්‍රේ", "fp%a"), ("ත්‍රේ", "f;%a"),
        ("භ්‍රේ", "fN%a"), ("ධ්‍රේ", "fO%a"),
        ("ෂ්‍රෙ", "fI%"), ("ඝ්‍රෙ", "f>%"), ("ශ්‍රෙ", "fY%"), ("ක්‍ෂ්‍රෙ", "fË%"),
        ("බ්‍රෙ", "fn%"), ("ඩ්‍රෙ", "fv%"), ("ෆ්‍රෙ", "f*%"), ("ග්‍රෙ", "f.%"),
        ("ක්‍රෙ", "fl%"), ("ම්‍රෙ", "fu%"), ("ප්‍රෙ", "fm%"), ("ද්‍රෙ", "fo%"),
        ("ස්‍රෙ", "fi%"), ("ට්‍රෙ", "fg%"), ("ච්‍රෙ", "fp%"), ("ත්‍රෙ", "f;%"),
        ("භ්‍රෙ", "fN%"), ("ධ්‍රෙ", "fO%"),
    ]
    for src, dst in replacements:
        t = t.replace(src, dst)

    special_forms = [
        ("ර්\u200d", "\xbe"),
        ("ර්", "\xbe"),
        ("මේ", "f\xef"),
        ("මී", "\xf3"),
        ("මි", "\xf1"),
        ("ම්", "\xef"),
        ("වී", "\xf9"),
        ("වි", "\xfa"),
        ("රැ", "r="), ("රෑ", "r+"),
        ("රු", "re"), ("රූ", "rE"),
        ("ශ්‍රී", "Y%S"), ("ශ්‍රි", "Y%s"),
        ("ක්‍ර", "l%"), ("ග්‍ර", ".%"), ("ප්‍ර", "m%"), ("බ්‍ර", "n%"),
        ("ද්‍ර", "o%"), ("ත්‍ර", ";%"), ("ශ්‍ර", "Y%"), ("ස්‍ර", "i%"),
        ("ම්‍ර", "u%"), ("ව්‍ර", "j%"), ("ඩ්‍ර", "v%"), ("ට්‍ර", "g%"),
        ("ෆ්‍ර", "*%"), ("භ්‍ර", "N%"), ("ධ්‍ර", "O%"), ("ඛ්‍ර", "L%"),
        ("ඝ්‍ර", ">%"),
        ("්‍ය", "H"), ("්‍ර", "%"),
        ("ළු", "<q"), ("ළූ", "<Q"),
        ("ඳු", "|q"), ("ඳූ", "|Q"),
        ("දැ", "oe"), ("දෑ", "oE"),
        ("දි", "os"), ("දී", "oS"),
        ("දු", "oq"), ("දූ", "oQ"),
        ("දෘ", "oD"),
        ("ඳැ", "|e"), ("ඳෑ", "|E"),
        ("ඳි", "|s"), ("ඳී", "|S"),
        ("කු", "l="), ("කූ", "l+"),
        ("ගු", ".="), ("ගූ", ".+"),
        ("තු", ";="), ("තූ", ";+"),
        ("භු", "N="), ("භූ", "N+"),
        ("ශු", "Y="), ("ශූ", "Y+"),
    ]
    for src, dst in special_forms:
        t = t.replace(src, dst)

    t = t.replace("\u200d", "")

    consonant_map = [
        ("ක්ෂ", "\xcb"),
        ("ඥ", "{"), ("ඤ", "["), ("ඛ", "L"), ("ඝ", ">"), ("ඟ", "\xd5"),
        ("ච", "p"), ("ඡ", "P"), ("ජ", "c"), ("ඣ", "CO"), ("ඦ", "fc"),
        ("ට", "g"), ("ඨ", "G"), ("ඩ", "v"), ("ඪ", "V"), ("ණ", "K"),
        ("ඬ", "ඬ"), ("ත", ";"), ("ථ", ":"), ("ද", "o"), ("ධ", "O"),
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


def _read_ttf_family(font_path: Path) -> str:
    tt = TTFont(str(font_path))
    name_tbl = tt["name"]
    for name_id in (16, 1):
        rec = name_tbl.getName(name_id, 3, 1, 0x409) or name_tbl.getName(name_id, 1, 0, 0)
        if rec:
            return rec.toUnicode().strip()
    return font_path.stem


def list_fonts() -> dict[str, Any]:
    """List drop-in custom FM/TTF fonts and installed Noto Indic/Latin system fonts."""
    fdir = get_fonts_dir()
    custom: list[dict[str, str]] = []
    if fdir.exists():
        for ext in ("*.ttf", "*.otf", "*.ttc"):
            for fp in sorted(fdir.glob(ext)):
                try:
                    fam = _read_ttf_family(fp)
                except Exception:
                    fam = fp.stem
                custom.append({"filename": fp.name, "family": fam, **path_info(fp)})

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

    return {
        "fonts_dir": path_info(fdir),
        "custom_fonts": custom,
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
            out.append(rf"{{\fn{en_family}\b1\fs{en_sz}}}{val}{{\fn{fm_family}\b0\fs{fm_sz}}}")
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
    en_font = ImageFont.truetype(str(en_font_path), 26) if (en_font_path and en_font_path.exists()) else ImageFont.load_default()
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
    font_file: str = "FMRashmee x.ttf",
    font_size: int | None = None,
    offset_s: float = 0.0,
    preset: str = "broadcast_16_9",
    mode: str = "phrase",
) -> dict[str, Any]:
    """Generate legacy Sinhala FM ASS captions ('phrase' or 'karaoke') + pre-render PIL proof PNG."""
    if not events:
        raise ValueError("events list cannot be empty.")
    cap_mode = (mode or "phrase").strip().lower()
    if cap_mode not in {"phrase", "karaoke"}:
        raise ValueError(f"Unsupported caption mode {mode!r}; use 'phrase' or 'karaoke'.")

    ass_path = to_container_path(out_ass)
    ass_path.parent.mkdir(parents=True, exist_ok=True)

    f_candidate = Path(font_file)
    if not f_candidate.is_absolute():
        f_candidate = get_fonts_dir() / font_file
    fm_font_path = to_container_path(str(f_candidate))
    if not fm_font_path.exists():
        raise FileNotFoundError(f"FM font file not found: {fm_font_path}")

    fm_family = _read_ttf_family(fm_font_path)
    en_family, en_ttf = resolve_system_font("en")

    if preset == "reel_9_16":
        main_sz = font_size or 64
        hi_sz = main_sz + 6
        top_sz = max(44, main_sz - 10)
        styles_block = (
            f"Style: Badge,{fm_family},36,&H00FFFFFF,&H004FD5FF,&HC00E1318,&HC00E1318,0,0,0,0,100,100,0,0,3,14,0,7,48,48,38,1\n"
            f"Style: Hook,{fm_family},{top_sz},&H004FD5FF,&H00FFFFFF,&H960D0606,&H960D0606,0,0,0,0,100,100,0,0,3,18,0,8,70,70,120,1\n"
            f"Style: Main,{fm_family},{main_sz},&H00FFFFFF,&H004FD5FF,&H00080808,&H90000000,0,0,0,0,100,100,0,0,1,4.5,2.5,2,75,75,265,1\n"
            f"Style: Highlight,{fm_family},{hi_sz},&H004FD5FF,&H00FFFFFF,&H00080808,&H90000000,0,0,0,0,100,100,0,0,1,5.0,3.0,2,75,75,265,1"
        )
    else:
        main_sz = font_size or 60
        hi_sz = main_sz + 4
        top_sz = 38
        badge_margin_r = max(140, width - 480)
        styles_block = (
            f"Style: Badge,{fm_family},38,&H00FFFFFF,&H004FD5FF,&HC00E1318,&HC00E1318,0,0,0,0,100,100,0,0,3,15,0,7,48,{badge_margin_r},38,1\n"
            f"Style: Hook,{fm_family},46,&H004FD5FF,&H00FFFFFF,&HC00E1318,&HC00E1318,0,0,0,0,100,100,0,0,3,15,0,8,80,80,44,1\n"
            f"Style: Main,{fm_family},{main_sz},&H00FFFFFF,&H004FD5FF,&H00080808,&H96000000,0,0,0,0,100,100,0,0,1,4.5,2.5,2,140,140,38,1\n"
            f"Style: Highlight,{fm_family},{hi_sz},&H004FD5FF,&H00FFFFFF,&H00080808,&H96000000,0,0,0,0,100,100,0,0,1,5.0,3.0,2,140,140,38,1"
        )

    size_map = {
        "Main": (main_sz, round(main_sz * 0.80)),
        "Highlight": (hi_sz, round(hi_sz * 0.81)),
        "Badge": (38 if preset != "reel_9_16" else 36, 30),
        "Hook": (top_sz, round(top_sz * 0.80)),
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
        "fm_font_family": fm_family,
        "en_font_family": en_family,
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
    font_size: int | None = None,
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
    font_family, _ = resolve_system_font(lang)
    spacing = 0

    if preset == "reel_9_16":
        main_sz = font_size or (48 if lang in {"si", "ta"} else 50)
        hi_sz = main_sz + 4
        hook_sz = main_sz - 4
        styles_block = (
            f"Style: Hook,{font_family},{hook_sz},&H004FD5FF,&H00FFFFFF,&H960D0606,&H960D0606,-1,0,0,0,100,100,{spacing},0,3,18,0,8,70,70,120,1\n"
            f"Style: Badge,{font_family},34,&H00FFFFFF,&H004FD5FF,&HC00E1318,&HC00E1318,-1,0,0,0,100,100,{spacing},0,3,14,0,7,48,48,38,1\n"
            f"Style: Main,{font_family},{main_sz},&H00FFFFFF,&H004FD5FF,&H00080808,&H90000000,-1,0,0,0,100,100,{spacing},0,1,4.5,2.5,2,80,80,265,1\n"
            f"Style: Highlight,{font_family},{hi_sz},&H004FD5FF,&H00FFFFFF,&H00080808,&H90000000,-1,0,0,0,100,100,{spacing},0,1,5.0,3.0,2,80,80,265,1"
        )
    else:
        main_sz = font_size or 48
        hi_sz = main_sz + 4
        hook_sz = 38
        badge_margin_r = max(140, width - 520)
        styles_block = (
            f"Style: Hook,{font_family},{hook_sz},&H004FD5FF,&H00FFFFFF,&HC00E1318,&HC00E1318,-1,0,0,0,100,100,{spacing},0,3,15,0,8,80,80,44,1\n"
            f"Style: Badge,{font_family},32,&H00FFFFFF,&H004FD5FF,&HC00E1318,&HC00E1318,-1,0,0,0,100,100,{spacing},0,3,15,0,7,48,{badge_margin_r},38,1\n"
            f"Style: Main,{font_family},{main_sz},&H00FFFFFF,&H004FD5FF,&H00080808,&H96000000,-1,0,0,0,100,100,{spacing},0,1,4.5,2.5,2,140,140,42,1\n"
            f"Style: Highlight,{font_family},{hi_sz},&H004FD5FF,&H00FFFFFF,&H00080808,&H96000000,-1,0,0,0,100,100,{spacing},0,1,5.0,3.0,2,140,140,42,1"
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
        "language": lang,
        "font_family": font_family,
        "spacing": spacing,
        "mode": cap_mode,
        "event_count": len(lines),
    }
