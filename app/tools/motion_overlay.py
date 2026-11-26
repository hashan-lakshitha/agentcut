"""Deterministic HTML frame(t) motion-graphics overlay engine (OpenFilm SPEC + Linnea tweaks.json) powered by Playwright Chromium -> FFmpeg RGBA pipe."""

from __future__ import annotations

import base64
import json
import subprocess
from pathlib import Path
from typing import Any

from app.paths import path_info, to_container_path
from app.tools.editor import _detect_video_encoder, _parse_fps
from app.tools.ingest import probe_video
from app.tools.sinhala_fm import build_fm_font_face_css

# Injected before overlay script runs (both in headless render and Studio live preview iframe)
VA_MOTION_RUNTIME_JS = r"""
(function () {
  if (window.__VA_RUNTIME_READY__) return;
  window.__VA_RUNTIME_READY__ = true;
  window.filmHost = { version: '2.1', name: 'agentcut-studio' };
  window.VA_TWEAKS = window.VA_TWEAKS || {};
  window.VA_BRANDKIT = window.VA_BRANDKIT || {};

  // Deterministic Motion Choreography & Easing Library (usable by any frame(t) HTML/3D scene)
  const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  const lerp = (a, b, p) => a + (b - a) * p;
  const easeOutCubic = (x) => 1 - Math.pow(1 - clamp(x), 3);
  const easeOutExpo = (x) => { const c = clamp(x); return c >= 1 ? 1 : 1 - Math.pow(2, -10 * c); };
  const easeOutBack = (x, s = 1.55) => { const c = clamp(x) - 1; return 1 + (s + 1) * Math.pow(c, 3) + s * Math.pow(c, 2); };
  const easeInOutQuart = (x) => { const c = clamp(x); return c < 0.5 ? 8 * c * c * c * c : 1 - Math.pow(-2 * c + 2, 4) / 2; };
  const spring = (t, stiffness = 170, damping = 16) => {
    const s = Math.max(0, Number(t || 0));
    if (s <= 0) return 0;
    const w0 = Math.sqrt(stiffness);
    const zeta = damping / (2 * w0);
    if (zeta < 1) {
      const wd = w0 * Math.sqrt(1 - zeta * zeta);
      return 1 - Math.exp(-zeta * w0 * s) * (Math.cos(wd * s) + (zeta * w0 / wd) * Math.sin(wd * s));
    }
    return 1 - Math.exp(-w0 * s) * (1 + w0 * s);
  };
  const stagger = (t, index, delay = 0.08, dur = 0.42) => easeOutCubic((Number(t || 0) - index * delay) / Math.max(0.01, dur));
  const env = (t, dur, inD = 0.4, outD = 0.4) => Math.min(easeOutCubic(t / Math.max(0.01, inD)), easeOutCubic((dur - t) / Math.max(0.01, outD)));
  window.VA_MOTION = { clamp, lerp, easeOutCubic, easeOutExpo, easeOutBack, easeInOutQuart, spring, stagger, env };

  // Live Browser Sinhala Unicode -> FM Legacy Converter (mirrors app/tools/sinhala_fm.py for real-time tweaks editing)
  const FM_MULTI = [
    ['ත්‍රෛ','ff;%'],['ශෛ','ffY'],['චෛ','ffp'],['ජෛ','ffc'],['කෛ','ffl'],['මෛ','ffu'],['පෛ','ffm'],['දෛ','ffo'],['තෛ','ff;'],['නෛ','ffk'],['ධෛ','ffO'],['වෛ','ffj'],['ප්‍රෞ','fm%!'],
    ['ෂ්‍යෝ','fIHda'],['ශ්‍යෝ','fYHda'],['ක්‍ෂ්‍යෝ','f\xcbHda'],['බ්‍යෝ','fnHda'],['ච්‍යෝ','fpHda'],['ඩ්‍යෝ','fvHda'],['ග්‍යෝ','f.Hda'],['ජ්‍යෝ','fcHda'],['ක්‍යෝ','flHda'],['ල්‍යෝ','f,Hda'],['ම්‍යෝ','fuHda'],['න්‍යෝ','fkHda'],['ප්‍යෝ','fmHda'],['ද්‍යෝ','foHda'],['ස්‍යෝ','fiHda'],['ට්‍යෝ','fgHda'],['ව්‍යෝ','fjHda'],['ත්‍යෝ','f;Hda'],
    ['ෂ්‍යො','fIHd'],['ශ්‍යො','fYHd'],['ක්‍ෂ්‍යො','f\xcbHd'],['බ්‍යො','fnHd'],['ව්‍යො','fjHd'],['ඩ්‍යො','fvHd'],['ග්‍යො','f.Hd'],['ජ්‍යො','fcHd'],['ක්‍යො','flHd'],['ම්‍යො','fuHd'],['ප්‍යො','fmHd'],['ද්‍යො','foHd'],['ස්‍යො','fiHd'],['ට්‍යො','fgHd'],['ත්‍යො','f;Hd'],
    ['ෂ්‍යෙ','fIH'],['ශ්‍යෙ','fYH'],['ක්‍ෂ්‍යෙ','f\xcbH'],['බ්‍යෙ','fnH'],['ඩ්‍යෙ','fvH'],['ග්‍යෙ','f.H'],['ජ්‍යෙ','fcH'],['ක්‍යෙ','flH'],['ම්‍යෙ','fuH'],['ප්‍යෙ','fmH'],['ද්‍යෙ','foH'],['ස්‍යෙ','fiH'],['ට්‍යෙ','fgH'],['ව්‍යෙ','fjH'],['ත්‍යෙ','f;H'],
    ['ෂ්‍රෝ','fI%da'],['ශ්‍රෝ','fY%da'],['ක්‍ෂ්‍රෝ','f\xcb%da'],['බ්‍රෝ','fn%da'],['ඩ්‍රෝ','fv%da'],['ග්‍රෝ','f.%da'],['ක්‍රෝ','fl%da'],['ම්‍රෝ','fu%da'],['ප්‍රෝ','fm%da'],['ද්‍රෝ','fo%da'],['ස්‍රෝ','fi%da'],['ට්‍රෝ','fg%da'],['ත්‍රෝ','f;%da'],
    ['ෂ්‍රො','fI%d'],['ශ්‍රො','fY%d'],['ක්‍ෂ්‍රො','f\xcb%d'],['බ්‍රො','fn%d'],['ඩ්‍රො','fv%d'],['ග්‍රො','f.%d'],['ක්‍රො','fl%d'],['ම්‍රො','fu%d'],['ප්‍රො','fm%d'],['ද්‍රො','fo%d'],['ස්‍රො','fi%d'],['ට්‍රො','fg%d'],['ත්‍රො','f;%d'],
    ['ෂ්‍රේ','fI%a'],['ශ්‍රේ','fY%a'],['ක්‍ෂ්‍රේ','f\xcb%a'],['බ්‍රේ','fn%a'],['ඩ්‍රේ','fv%a'],['ග්‍රේ','f.%a'],['ක්‍රේ','fl%a'],['ම්‍රේ','fu%a'],['ප්‍රේ','fm%a'],['ද්‍රේ','fo%a'],['ස්‍රේ','fi%a'],['ට්‍රේ','fg%a'],['ත්‍රේ','f;%a'],
    ['ෂ්‍රෙ','fI%'],['ශ්‍රෙ','fY%'],['ක්‍ෂ්‍රෙ','f\xcb%'],['බ්‍රෙ','fn%'],['ඩ්‍රෙ','fv%'],['ග්‍රෙ','f.%'],['ක්‍රෙ','fl%'],['ම්‍රෙ','fu%'],['ප්‍රෙ','fm%'],['ද්‍රෙ','fo%'],['ස්‍රෙ','fi%'],['ට්‍රෙ','fg%'],['ත්‍රෙ','f;%'],
    ['ක්‍ෂෞ','f\xcb!'],['ක්ෂෞ','f\xcb!'],['ක්‍ෂෝ','f\xcbda'],['ක්ෂෝ','f\xcbda'],['ක්‍ෂො','f\xcbd'],['ක්ෂො','f\xcbd'],['ක්‍ෂේ','f\xcba'],['ක්ෂේ','f\xcba'],['ක්‍ෂෙ','f\xcb'],['ක්ෂෙ','f\xcb'],
    ['ක්‍ෂ','\xcb'],['ක්ෂ','\xcb'],['ර්\u200d','\xbe'],['ර්','\xbe'],
    ['ශ්‍රී','Y%S'],['ශ්‍රි','Y%s'],
    ['ක්‍ර','l%'],['ග්‍ර','.%'],['ප්‍ර','m%'],['බ්‍ර','n%'],['ද්‍ර','o%'],['ත්‍ර',';%'],['ශ්‍ර','Y%'],['ස්‍ර','i%'],['ම්‍ර','u%'],['ව්‍ර','j%'],['ඩ්‍ර','v%'],['ට්‍ර','g%'],['ෆ්‍ර','*%'],['භ්‍ර','N%'],['ධ්‍ර','O%'],
    ['්‍ය','H'],['්‍ර','%'],
    ['මේ','f\xef'],['මී','\xf3'],['මි','\xf1'],['ම්','\xef'],
    ['වී','\xf9'],['වි','\xfa'],['ව්','\xf5'],
    ['ඩී','\xe4'],['ඩි','\xe3'],['ඩ්','\xe2'],
    ['ටී','\xe1'],['ටි','\xe0'],['ට්','\xdc'],
    ['බී','\xee'],['බි','\xed'],['බ්','\xec'],
    ['චී','\xd2'],['චි','\xd1'],['ච්','\xc9'],
    ['ජී','\xd4'],['ජි','\xc2'],['ජ්','\xca'],
    ['ඹී','\xf6'],['ඹි','\xf4'],['ඹ්','\xf2'],
    ['රී','\xdf'],['රි','\xcd'],
    ['ඬූ','\xfc'],['ඬු','\xfb'],['ඬී','\xb0'],['ඬි','\xaf'],['ඬ්','\xe5'],
    ['ඳී','\xa3'],['ඳි','\xa2'],['ඳු','\xf7'],['ඳූ','|Q'],
    ['දී','\xa7'],['දි','\xc8'],['දු','\xf8'],['දූ','\xa5'],
    ['ලූ','\xc6'],['ලු','\xa8'],
    ['රැ','r='],['රෑ','r+'],['රු','re'],['රූ','rE'],
    ['ළු','<q'],['ළූ','<Q'],['දැ','oe'],['දෑ','oE'],['දෘ','oD'],['ඳැ','|e'],['ඳෑ','|E'],
    ['කු','l='],['කූ','l+'],['ගු','.='],['ගූ','.+'],['ඟු','\xd5='],['ඟූ','\xd5+'],['තු',';='],['තූ',';+'],['භු','N='],['භූ','N+'],['ශු','Y='],['ශූ','Y+']
  ];
  const FM_CONS = [
    ['ඥ','{'],['ඤ','['],['ඛ','L'],['ඝ','>'],['ඟ','\xd5'],['ච','p'],['ඡ','P'],['ජ','c'],['ඣ','CO'],['ඦ','fc'],
    ['ට','g'],['ඨ','G'],['ඩ','v'],['ඪ','V'],['ණ','K'],['ඬ','\xae'],['ත',';'],['ථ',':'],['ද','o'],['ධ','O'],
    ['න','k'],['ඳ','|'],['ප','m'],['ඵ','M'],['බ','n'],['භ','N'],['ම','u'],['ඹ','U'],['ය','h'],['ර','r'],
    ['ල',','],['ව','j'],['ශ','Y'],['ෂ','I'],['ස','i'],['හ','y'],['ළ','<'],['ෆ','*'],['ක','l'],['ග','.']
  ];
  const FM_VOW = [
    ['අ','w'],['ආ','wd'],['ඇ','we'],['ඈ','wE'],['ඉ','b'],['ඊ','B'],['උ','W'],['ඌ','W!'],
    ['එ','t'],['ඒ','ta'],['ඓ','ft'],['ඔ','T'],['ඕ','Ta'],['ඖ','T!'],['ඍ','D'],
    ['ං','x'],['ඃ','H'],['්','a'],['ා','d'],['ැ','e'],['ෑ','E'],['ි','s'],['ී','S'],
    ['ු','q'],['ූ','Q'],['ෘ','D'],['ෲ','DD'],['ෟ','!']
  ];
  function unicodeToFmJs(text) {
    if (!text) return '';
    let t = String(text).replace(/\u200b/g, '').replace(/—/g, '-').replace(/,/g, '"').replace(/\./g, '\xa1').replace(/\?/g, '@').replace(/!/g, '\xe6').replace(/'/g, 'z');
    for (const [s, d] of FM_MULTI) t = t.split(s).join(d);
    t = t.replace(/\u200d/g, '');
    for (const [u, f] of FM_CONS) {
      t = t.split(u + 'ෞ').join('f' + f + '!').split(u + 'ෝ').join('f' + f + 'da').split(u + 'ො').join('f' + f + 'd').split(u + 'ේ').join('f' + f + 'a').split(u + 'ෙ').join('f' + f);
    }
    for (const [u, f] of FM_CONS) t = t.split(u).join(f);
    for (const [s, d] of FM_VOW) t = t.split(s).join(d);
    return t;
  }
  function escHtml(s) {
    return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function formatFmHtmlJs(text) {
    const raw = String(text || '');
    if (!/[\u0D80-\u0DFF]/.test(raw)) return escHtml(raw);
    return raw.replace(/([\u0D80-\u0DFF][\u0D80-\u0DFF\u200c\u200d]*(?:[ \t]+[\u0D80-\u0DFF][\u0D80-\u0DFF\u200c\u200d]*)*)/g, function (m) {
      return '<span class="va-fm">' + escHtml(unicodeToFmJs(m)) + '</span>';
    });
  }
  window.VA_FM = { unicodeToFm: unicodeToFmJs, formatHtml: formatFmHtmlJs };

  function applyBrandKit(bk) {
    if (!bk || typeof bk !== 'object') return;
    window.VA_BRANDKIT = bk;
    const root = document.documentElement;
    const c = bk.colors || {};
    if (c.primary) root.style.setProperty('--va-primary', c.primary);
    if (c.accent) root.style.setProperty('--va-accent', c.accent);
    if (c.surface) root.style.setProperty('--va-surface', c.surface);
    if (c.text) root.style.setProperty('--va-text', c.text);
    if (c.muted) root.style.setProperty('--va-muted', c.muted);
    if (c.danger) root.style.setProperty('--va-danger', c.danger);
    const f = bk.fonts || {};
    if (f.sinhala) root.style.setProperty('--va-font-si', '"' + f.sinhala + '", "Noto Sans Sinhala", sans-serif');
    if (f.english) root.style.setProperty('--va-font-en', '"' + f.english + '", "Inter", system-ui, sans-serif');
    const fmMode = (f.sinhala_font_mode || 'fm') === 'fm';
    if (window.VA_FM) {
      document.querySelectorAll('[data-va-id], .kw, .va-auto-fm').forEach(function (el) {
        if (el.getAttribute('data-va-text-target') === 'none') return;
        if (el.querySelector && el.querySelector('.kw')) return;
        let raw = el.getAttribute('data-va-raw');
        if (raw === null) {
          if (el.querySelector && el.querySelector('.va-fm')) return;
          raw = (el.textContent || '');
          if (!/[\u0D80-\u0DFF]/.test(raw)) return;
          el.setAttribute('data-va-raw', raw);
        }
        if (fmMode && /[\u0D80-\u0DFF]/.test(raw)) {
          el.innerHTML = window.VA_FM.formatHtml(raw);
        } else {
          el.textContent = raw;
        }
      });
    }
  }

  function applyTweaks(tweaks, t) {
    if (tweaks && typeof tweaks === 'object') {
      window.VA_TWEAKS = tweaks;
    }
    const map = window.VA_TWEAKS || {};
    const els = document.querySelectorAll('[data-va-id]');
    els.forEach(function (el) {
      const id = el.getAttribute('data-va-id');
      const tw = map[id];
      if (!tw || typeof tw !== 'object') return;

      if (tw.hidden) {
        el.style.visibility = 'hidden';
        return;
      } else {
        el.style.visibility = '';
      }

      if (typeof t === 'number') {
        if (typeof tw.t0 === 'number' && t < tw.t0) {
          el.style.visibility = 'hidden';
          return;
        }
        if (typeof tw.t1 === 'number' && t > tw.t1) {
          el.style.visibility = 'hidden';
          return;
        }
      }

      if (typeof tw.text === 'string' && el.getAttribute('data-va-text-target') !== 'none') {
        const prevRaw = el.getAttribute('data-va-raw');
        if (prevRaw !== tw.text) {
          el.setAttribute('data-va-raw', tw.text);
          const fmMode = ((window.VA_BRANDKIT && window.VA_BRANDKIT.fonts && window.VA_BRANDKIT.fonts.sinhala_font_mode) || 'fm') === 'fm';
          if (fmMode && /[\u0D80-\u0DFF]/.test(tw.text) && window.VA_FM) {
            el.innerHTML = window.VA_FM.formatHtml(tw.text);
          } else {
            el.textContent = tw.text;
          }
        }
      }
      if (tw.color) el.style.color = tw.color;
      if (tw.bg_color) el.style.backgroundColor = tw.bg_color;
      if (typeof tw.font_size === 'number' && tw.font_size > 6) {
        el.style.fontSize = tw.font_size + 'px';
      }
      if (typeof tw.opacity === 'number') {
        const curOp = parseFloat(getComputedStyle(el).opacity || '1');
        el.style.opacity = String(Math.max(0, Math.min(1, curOp * tw.opacity)));
      }
      const dx = Number(tw.dx || 0);
      const dy = Number(tw.dy || 0);
      const sc = typeof tw.scale === 'number' ? tw.scale : 1;
      const rot = Number(tw.rotation || 0);
      el.style.translate = (dx !== 0 || dy !== 0) ? (dx + 'px ' + dy + 'px') : '';
      el.style.scale = sc !== 1 ? String(sc) : '';
      el.style.rotate = rot !== 0 ? (rot + 'deg') : '';
    });
  }

  function listElements() {
    const out = [];
    const vw = window.innerWidth || 1920;
    const vh = window.innerHeight || 1080;
    document.querySelectorAll('[data-va-id]').forEach(function (el) {
      const id = el.getAttribute('data-va-id');
      const label = el.getAttribute('data-va-label') || id;
      const rect = el.getBoundingClientRect();
      const cs = getComputedStyle(el);
      out.push({
        id: id,
        label: label,
        text: (el.getAttribute('data-va-raw') || el.textContent || '').trim(),
        editable_text: el.getAttribute('data-va-text-target') !== 'none',
        color: cs.color,
        font_size: parseFloat(cs.fontSize || '24'),
        vw: vw,
        vh: vh,
        rect: {
          x: rect.left / vw,
          y: rect.top / vh,
          w: rect.width / vw,
          h: rect.height / vh,
          px_x: Math.round(rect.left),
          px_y: Math.round(rect.top),
          px_w: Math.round(rect.width),
          px_h: Math.round(rect.height),
        }
      });
    });
    return out;
  }

  async function seekTo(t, tweaks, brandkit) {
    if (brandkit) applyBrandKit(brandkit);
    if (tweaks) window.VA_TWEAKS = tweaks;
    if (window.film && typeof window.film.frame === 'function') {
      await window.film.frame(Number(t || 0));
    }
    applyTweaks(window.VA_TWEAKS, Number(t || 0));
    return listElements();
  }

  window.VA = {
    applyBrandKit: applyBrandKit,
    applyTweaks: applyTweaks,
    listElements: listElements,
    seekTo: seekTo,
  };

  window.addEventListener('message', async function (ev) {
    const msg = ev.data;
    if (!msg || typeof msg !== 'object') return;
    if (msg.type === 'va:seek') {
      const elements = await seekTo(msg.t || 0, msg.tweaks, msg.brandkit);
      if (window.parent && window.parent !== window) {
        window.parent.postMessage({ type: 'va:elements', overlayId: msg.overlayId || null, elements: elements }, '*');
      }
    }
  });
})();
"""


def playwright_available() -> bool:
    """Return True if playwright Python package and a Chromium browser executable are available."""
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
        import playwright  # noqa: F401

        return True
    except Exception:
        return False


CHROMIUM_RENDER_ARGS = [
    "--no-sandbox",
    "--disable-gpu-sandbox",
    "--font-render-hinting=none",
    "--use-gl=angle",
    "--use-angle=swiftshader",
    "--enable-webgl",
    "--ignore-gpu-blocklist",
]


def _safe_inline_json(obj: Any) -> str:
    """Serialize JSON safely for inline <script> embedding (prevents </script> breakout)."""
    return (
        json.dumps(obj, ensure_ascii=False)
        .replace("&", "\\u0026")
        .replace("<", "\\u003c")
        .replace(">", "\\u003e")
        .replace("\u2028", "\\u2028")
        .replace("\u2029", "\\u2029")
    )


def _hex_to_rgba_dict(bg_color: str | None) -> dict[str, int]:
    c = (bg_color or "#0A0E17").strip().lstrip("#")
    if len(c) == 3:
        c = "".join(ch * 2 for ch in c)
    if len(c) != 6:
        return {"r": 10, "g": 14, "b": 23, "a": 1}
    try:
        return {"r": int(c[0:2], 16), "g": int(c[2:4], 16), "b": int(c[4:6], 16), "a": 1}
    except ValueError:
        return {"r": 10, "g": 14, "b": 23, "a": 1}


def inject_runtime_into_html(
    html_text: str,
    *,
    tweaks: dict[str, Any] | None = None,
    brandkit: dict[str, Any] | None = None,
    embed_fonts_base64: bool = True,
) -> str:
    """Inject VA_MOTION_RUNTIME_JS + FM @font-face CSS + initial tweaks/brandkit cleanly into an overlay HTML document."""
    bk = brandkit or {}
    fm_font_name = (bk.get("fonts") or {}).get("sinhala_fm") or "FMRashmee x.ttf"
    fm_css = build_fm_font_face_css(fm_font_name, embed_base64=embed_fonts_base64)
    style_tag = f"<style id=\"va-fm-font-css\">\n{fm_css}\n</style>\n" if fm_css else ""
    seed = (
        f"{style_tag}<script>\n"
        f"window.VA_TWEAKS = {_safe_inline_json(tweaks or {})};\n"
        f"window.VA_BRANDKIT = {_safe_inline_json(bk)};\n"
        f"{VA_MOTION_RUNTIME_JS}\n"
        "</script>\n"
    )
    lower = html_text.lower()
    idx = lower.find("<head>")
    if idx != -1:
        pos = idx + len("<head>")
        return html_text[:pos] + "\n" + seed + html_text[pos:]
    return seed + html_text


def _ensure_playwright():
    try:
        from playwright.sync_api import sync_playwright

        return sync_playwright
    except Exception as exc:
        raise RuntimeError(
            "Playwright is not installed in this runtime. Rebuild Docker image (`docker compose up -d --build`) "
            "or install `playwright` + `playwright install chromium`."
        ) from exc


def render_html_overlay_proof(
    html_path: str,
    out_png: str,
    *,
    t: float = 1.5,
    width: int = 1920,
    height: int = 1080,
    tweaks: dict[str, Any] | None = None,
    brandkit: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Render a single deterministic transparent PNG at time t from an HTML frame(t) overlay for visual proofing."""
    sync_playwright = _ensure_playwright()
    src = to_container_path(html_path).resolve()
    if not src.exists():
        raise FileNotFoundError(f"Overlay HTML not found: {src}")
    out_file = to_container_path(out_png)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    html_raw = src.read_text(encoding="utf-8")
    html_doc = inject_runtime_into_html(html_raw, tweaks=tweaks, brandkit=brandkit)

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=CHROMIUM_RENDER_ARGS)
        try:
            ctx = browser.new_context(viewport={"width": int(width), "height": int(height)}, device_scale_factor=1)
            page = ctx.new_page()
            page.set_content(html_doc, wait_until="load")
            page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
            page.evaluate("async () => { if (window.film && window.film.ready) { await (typeof window.film.ready === 'function' ? window.film.ready() : window.film.ready); } }")
            elements = page.evaluate(
                "async ([t, tw, bk]) => await window.VA.seekTo(t, tw, bk)",
                [float(t), tweaks or {}, brandkit or {}],
            )
            page.screenshot(path=str(out_file), omit_background=True)
        finally:
            browser.close()

    return {
        "ok": True,
        "proof_png": path_info(out_file),
        "t": round(float(t), 3),
        "width": int(width),
        "height": int(height),
        "elements": elements or [],
    }


def render_html_overlay_video(
    html_path: str,
    out_path: str,
    *,
    duration_s: float = 5.0,
    width: int = 1920,
    height: int = 1080,
    fps: float = 30.0,
    tweaks: dict[str, Any] | None = None,
    brandkit: dict[str, Any] | None = None,
    base_video_path: str | None = None,
    start_in_video_s: float = 0.0,
    encoder: str = "auto",
    crf: int = 18,
    proof_png: str | None = None,
    bg_color: str | None = None,
    audio_path: str | None = None,
) -> dict[str, Any]:
    """Stream deterministic RGBA PNG frames from Chromium window.film.frame(t) directly into FFmpeg.

    - If `base_video_path` is provided: composites overlay at `start_in_video_s` onto the base video (copying audio).
    - If `base_video_path` is None and `out_path` ends with `.mp4`: renders a **Full-Canvas Faceless/Motion MP4**
      over `bg_color` (default `#0A0E17`), optionally muxing & mastering `audio_path` (e.g. edge-tts voiceover) at `-14 LUFS`.
    - Otherwise: exports standalone transparent overlay video (.mov ProRes 4444 or .webm VP9 alpha).
    """
    sync_playwright = _ensure_playwright()
    src_html = to_container_path(html_path).resolve()
    if not src_html.exists():
        raise FileNotFoundError(f"Overlay HTML not found: {src_html}")
    out_file = to_container_path(out_path)
    out_file.parent.mkdir(parents=True, exist_ok=True)

    base_vid: Path | None = None
    if base_video_path:
        base_vid = to_container_path(base_video_path).resolve()
        if not base_vid.exists():
            raise FileNotFoundError(f"Base video not found: {base_vid}")
        meta = probe_video(str(base_vid), detect_silences=False, detect_cuts=False)
        width = int(meta["video"]["width"])
        height = int(meta["video"]["height"])
        _, fps = _parse_fps(meta["video"]["fps_raw"] or str(fps))

    aud_file: Path | None = None
    if audio_path:
        aud_file = to_container_path(audio_path).resolve()
        if not aud_file.exists():
            raise FileNotFoundError(f"Audio track not found: {aud_file}")

    fps_val = max(1.0, float(fps))
    dur = max(0.1, float(duration_s))
    total_frames = max(1, int(round(dur * fps_val)))
    proof_idx = min(total_frames - 1, int(round(total_frames * 0.35)))
    proof_file = to_container_path(proof_png) if proof_png else None
    if proof_file:
        proof_file.parent.mkdir(parents=True, exist_ok=True)

    html_raw = src_html.read_text(encoding="utf-8")
    html_doc = inject_runtime_into_html(html_raw, tweaks=tweaks, brandkit=brandkit)

    is_full_canvas_mp4 = base_vid is None and out_file.suffix.lower() == ".mp4"

    # Build FFmpeg command consuming PNG stream from stdin
    if base_vid is not None:
        enc_args = _detect_video_encoder(encoder, crf=crf, preview=False)
        st = max(0.0, float(start_in_video_s))
        en = st + dur
        filter_complex = (
            f"[1:v]setpts=PTS-STARTPTS+{st:.4f}/TB,format=rgba[ov];"
            f"[0:v][ov]overlay=x=0:y=0:enable='between(t,{st:.4f},{en:.4f})':eof_action=pass:format=auto,format=yuv420p[vout]"
        )
        ff_cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-i",
            str(base_vid),
            "-f",
            "image2pipe",
            "-vcodec",
            "png",
            "-framerate",
            f"{fps_val:.4f}",
            "-i",
            "-",
            "-filter_complex",
            filter_complex,
            "-map",
            "[vout]",
            "-map",
            "0:a?",
            *enc_args,
            "-c:a",
            "copy",
            "-movflags",
            "+faststart",
            str(out_file),
        ]
    elif is_full_canvas_mp4:
        enc_args = _detect_video_encoder(encoder, crf=crf, preview=False)
        ff_cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-f",
            "image2pipe",
            "-vcodec",
            "png",
            "-framerate",
            f"{fps_val:.4f}",
            "-i",
            "-",
        ]
        if aud_file is not None:
            ff_cmd.extend(
                [
                    "-i",
                    str(aud_file),
                    "-map",
                    "0:v:0",
                    "-map",
                    "1:a:0",
                    "-vf",
                    "format=yuv420p",
                    *enc_args,
                    "-af",
                    "loudnorm=I=-14:TP=-1.5:LRA=8",
                    "-c:a",
                    "aac",
                    "-b:a",
                    "192k",
                    "-ar",
                    "48000",
                    "-shortest",
                    "-movflags",
                    "+faststart",
                    str(out_file),
                ]
            )
        else:
            ff_cmd.extend(
                [
                    "-vf",
                    "format=yuv420p",
                    *enc_args,
                    "-an",
                    "-movflags",
                    "+faststart",
                    str(out_file),
                ]
            )
    else:
        ext = out_file.suffix.lower()
        if ext == ".webm":
            codec_args = ["-c:v", "libvpx-vp9", "-pix_fmt", "yuva420p", "-b:v", "0", "-crf", "24"]
        else:
            # Default transparent ProRes 4444 (.mov) for lossless alpha handoff / compositing
            if ext != ".mov":
                out_file = out_file.with_suffix(".mov")
            codec_args = ["-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le"]
        ff_cmd = [
            "ffmpeg",
            "-y",
            "-hide_banner",
            "-f",
            "image2pipe",
            "-vcodec",
            "png",
            "-framerate",
            f"{fps_val:.4f}",
            "-i",
            "-",
            *codec_args,
            str(out_file),
        ]

    ff_proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    assert ff_proc.stdin is not None
    elements: list[dict[str, Any]] = []

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=CHROMIUM_RENDER_ARGS)
            try:
                ctx = browser.new_context(viewport={"width": int(width), "height": int(height)}, device_scale_factor=1)
                page = ctx.new_page()
                cdp = ctx.new_cdp_session(page)
                # Opaque matte studio backdrop for Full-Canvas MP4, transparent alpha for overlays
                bg_rgba = _hex_to_rgba_dict(bg_color) if is_full_canvas_mp4 else {"r": 0, "g": 0, "b": 0, "a": 0}
                cdp.send("Emulation.setDefaultBackgroundColorOverride", {"color": bg_rgba})
                page.set_content(html_doc, wait_until="load")
                page.evaluate("() => document.fonts ? document.fonts.ready : Promise.resolve()")
                page.evaluate(
                    "async () => { if (window.film && window.film.ready) { await (typeof window.film.ready === 'function' ? window.film.ready() : window.film.ready); } }"
                )
                page.evaluate("([tw, bk]) => { window.VA.applyBrandKit(bk); window.VA_TWEAKS = tw; }", [tweaks or {}, brandkit or {}])

                for idx in range(total_frames):
                    t = idx / fps_val
                    if idx == proof_idx:
                        elements = page.evaluate("async (t) => await window.VA.seekTo(t)", t) or []
                    else:
                        page.evaluate("async (t) => { if (window.film && window.film.frame) await window.film.frame(t); window.VA.applyTweaks(window.VA_TWEAKS, t); }", t)
                    shot = cdp.send("Page.captureScreenshot", {"format": "png", "fromSurface": True})
                    png_bytes = base64.b64decode(shot["data"])
                    if proof_file and idx == proof_idx:
                        proof_file.write_bytes(png_bytes)
                    ff_proc.stdin.write(png_bytes)
            finally:
                browser.close()
    except Exception:
        ff_proc.kill()
        raise
    finally:
        try:
            ff_proc.stdin.close()
        except Exception:
            pass
        ff_proc.stdin = None

    stderr_bytes = ff_proc.stderr.read() if ff_proc.stderr else b""
    ff_proc.wait()
    if ff_proc.returncode != 0:
        err_txt = (stderr_bytes or b"").decode("utf-8", errors="replace")[-2000:]
        raise RuntimeError(f"FFmpeg HTML overlay render failed:\n{err_txt}")

    return {
        "ok": True,
        "output": path_info(out_file),
        "proof_png": path_info(proof_file) if proof_file and proof_file.exists() else None,
        "frames_rendered": total_frames,
        "duration_s": round(dur, 3),
        "width": int(width),
        "height": int(height),
        "fps": round(fps_val, 3),
        "composited_on_video": base_vid is not None,
        "elements": elements,
    }
