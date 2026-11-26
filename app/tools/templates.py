"""OpenMotion-inspired declarative Sri Lankan Motion.md Template Library (deterministic window.film.frame(t) HTML scenes)."""

from __future__ import annotations

import html
import json
import uuid
from pathlib import Path
from typing import Any

from app.paths import path_info, to_container_path
from app.tools.workspace import get_brandkit, load_manifest, save_manifest

# Declarative template catalog (slots are JSON/HTML tokens, never buried in JS logic)
MOTION_TEMPLATES: dict[str, dict[str, Any]] = {
    "sl_news_lower_third": {
        "id": "sl_news_lower_third",
        "name": "Sri Lanka Broadcast Lower-Third",
        "category": "broadcast",
        "description": "PiP-safe left-anchored news/parliament speaker card with accent bar, LIVE/topic tag, Sinhala/English name & designation.",
        "supported_aspects": ["16:9", "9:16"],
        "default_duration_s": 6.0,
        "slots": {
            "badge": "PARLIAMENT LIVE",
            "title": "අමාත්‍යතුමාගේ විශේෂ ප්‍රකාශය",
            "subtitle": "Clean Sri Lanka 2026 | ජාතික ප්‍රතිපත්ති සංවාදය",
        },
    },
    "reel_hook_card": {
        "id": "reel_hook_card",
        "name": "Viral Reel Hook Banner (0-3s)",
        "category": "social_reel",
        "description": "Punchy kinetic top/center hook card engineered to freeze scroll in the first 3 seconds on Shorts, Reels & TikTok.",
        "supported_aspects": ["9:16", "16:9", "1:1"],
        "default_duration_s": 3.5,
        "slots": {
            "kicker": "BREAKING INSIGHT",
            "headline": "ඇත්තටම මේකෙන් රටට වෙන්නේ මොකක්ද?",
            "footer": "අවසානය දක්වා බලන්න",
        },
    },
    "stat_counter_callout": {
        "id": "stat_counter_callout",
        "name": "Animated Stat Counter Callout",
        "category": "explainer",
        "description": "Ali Abdaal / Dan Martell style floating metric card with smooth eased count-up animation and accent progress bar.",
        "supported_aspects": ["9:16", "16:9", "1:1"],
        "default_duration_s": 4.5,
        "slots": {
            "label": "ජාතික අයවැය ඉතිරිය",
            "prefix": "Rs. ",
            "target_number": "450",
            "suffix": "B",
            "caption": "පසුගිය වසරට වඩා 34% ක වර්ධනයක්",
        },
    },
    "quote_highlight_card": {
        "id": "quote_highlight_card",
        "name": "Editorial Quote Highlight Card",
        "category": "editorial",
        "description": "Frosted glassmorphism Sinhala/English quote block with bold quotation mark and speaker attribution.",
        "supported_aspects": ["16:9", "9:16", "1:1"],
        "default_duration_s": 5.5,
        "slots": {
            "quote": "“සැබෑ වෙනස ආරම්භ වන්නේ විනිවිදභාවයෙන් සහ වගවීමෙන්.”",
            "author": "— පාර්ලිමේන්තු විවාදය 2026",
        },
    },
    "floating_topic_pill": {
        "id": "floating_topic_pill",
        "name": "Top-Left Chapter / Topic Pill",
        "category": "broadcast",
        "description": "Minimal top-left floating pill with pulsing accent dot to anchor chapter or debate topic without obstructing faces.",
        "supported_aspects": ["16:9", "9:16", "1:1"],
        "default_duration_s": 8.0,
        "slots": {
            "step": "01",
            "topic": "ආර්ථික ප්‍රතිසංස්කරණ",
        },
    },
    "split_comparison_card": {
        "id": "split_comparison_card",
        "name": "Fact-Check / Before vs After Card",
        "category": "explainer",
        "description": "Two-column animated comparison card for Myth vs Fact, Before vs After, or Budget Comparison reels.",
        "supported_aspects": ["16:9", "9:16"],
        "default_duration_s": 5.5,
        "slots": {
            "header": "සංසන්දනය | FACT CHECK",
            "left_title": "කලින් තත්ත්වය",
            "left_body": "ප්‍රමාද වූ ක්‍රියාවලිය සහ ඉහළ වියදම",
            "right_title": "නව ක්‍රමය",
            "right_body": "ඩිජිටල්කරණය සහ 100% විනිවිදභාවය",
        },
    },
}


def list_motion_templates() -> dict[str, Any]:
    """Return catalog of all declarative Motion.md templates with editable slots."""
    return {
        "ok": True,
        "count": len(MOTION_TEMPLATES),
        "templates": list(MOTION_TEMPLATES.values()),
    }


def _esc(v: Any) -> str:
    return html.escape(str(v if v is not None else ""))


def _base_html(title: str, body_html: str, css_extra: str, frame_js: str, duration_s: float, brandkit: dict[str, Any]) -> str:
    colors = brandkit.get("colors") or {}
    fonts = brandkit.get("fonts") or {}
    return f"""<!doctype html>
<html lang="si">
<head>
<meta charset="utf-8">
<title>{_esc(title)}</title>
<style>
  :root {{
    --va-primary: {colors.get('primary', '#F5B041')};
    --va-accent: {colors.get('accent', '#38BDF8')};
    --va-surface: {colors.get('surface', '#0B1120')};
    --va-text: {colors.get('text', '#F8FAFC')};
    --va-muted: {colors.get('muted', '#94A3B8')};
    --va-danger: {colors.get('danger', '#EF4444')};
    --va-font-si: "{fonts.get('sinhala', 'Noto Sans Sinhala')}", "Noto Sans Sinhala", "Noto Sans Tamil", sans-serif;
    --va-font-en: "{fonts.get('english', 'Inter')}", "DejaVu Sans", system-ui, sans-serif;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  html, body {{
    width: 100%; height: 100%;
    overflow: hidden;
    background: transparent !important;
    font-family: var(--va-font-si), var(--va-font-en);
    color: var(--va-text);
    -webkit-font-smoothing: antialiased;
  }}
  .stage {{
    position: relative;
    width: 100vw;
    height: 100vh;
    pointer-events: none;
  }}
  [data-va-id] {{
    pointer-events: auto;
    will-change: transform, opacity;
  }}
  {css_extra}
</style>
</head>
<body>
<div class="stage">
{body_html}
</div>
<script>
(function () {{
  const DUR = {float(duration_s):.3f};
  const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
  const easeOut = x => 1 - Math.pow(1 - clamp(x), 3);
  const easeIn = x => Math.pow(clamp(x), 3);
  const env = (t, inDur = 0.45, outDur = 0.40) => {{
    const aIn = easeOut(t / Math.max(0.05, inDur));
    const aOut = t > (DUR - outDur) ? 1 - easeIn((t - (DUR - outDur)) / Math.max(0.05, outDur)) : 1;
    return clamp(aIn * aOut);
  }};
  window.film = {{
    duration: DUR,
    ready: () => (document.fonts ? document.fonts.ready : Promise.resolve()),
    frame(t) {{
      {frame_js}
    }}
  }};
  if (!window.filmHost) {{
    const t0 = performance.now();
    const tick = () => {{
      const t = ((performance.now() - t0) / 1000) % DUR;
      window.film.frame(t);
      requestAnimationFrame(tick);
    }};
    window.film.ready().then(tick);
  }}
}})();
</script>
</body>
</html>
"""


def build_template_html(template_id: str, params: dict[str, Any] | None, duration_s: float, brandkit: dict[str, Any]) -> str:
    """Compile a declarative template + user slot params + BrandKit into a deterministic frame(t) HTML document."""
    if template_id not in MOTION_TEMPLATES:
        raise ValueError(f"Unknown template_id {template_id!r}; available: {list(MOTION_TEMPLATES)}")
    tpl = MOTION_TEMPLATES[template_id]
    slots = dict(tpl["slots"])
    for k, v in (params or {}).items():
        if v is not None:
            slots[k] = v

    if template_id == "sl_news_lower_third":
        css = """
        .lt-wrap {
          position: absolute; left: 5.5vw; bottom: 11vh; max-width: 66vw;
          display: flex; align-items: stretch; gap: 0;
          filter: drop-shadow(0 16px 36px rgba(0,0,0,0.55));
        }
        .lt-bar {
          width: 10px; border-radius: 6px 0 0 6px;
          background: linear-gradient(180deg, var(--va-primary), var(--va-accent));
        }
        .lt-card {
          background: color-mix(in srgb, var(--va-surface) 92%, transparent);
          border: 1px solid rgba(255,255,255,0.14); border-left: none;
          border-radius: 0 16px 16px 0; padding: 18px 30px 20px 24px;
          backdrop-filter: blur(14px);
        }
        .lt-badge {
          display: inline-block; background: var(--va-danger); color: #fff;
          font-family: var(--va-font-en); font-size: 16px; font-weight: 800;
          letter-spacing: 0.12em; text-transform: uppercase;
          padding: 4px 12px; border-radius: 6px; margin-bottom: 10px;
        }
        .lt-title { font-size: 38px; font-weight: 800; line-height: 1.25; color: var(--va-text); }
        .lt-sub { font-size: 22px; font-weight: 500; color: var(--va-primary); margin-top: 6px; }
        """
        body = f"""
        <div class="lt-wrap" id="lt-root" data-va-id="lower_third_box" data-va-label="Lower Third Container" data-va-text-target="none">
          <div class="lt-bar"></div>
          <div class="lt-card">
            <div class="lt-badge" data-va-id="badge" data-va-label="Badge Tag">{_esc(slots['badge'])}</div>
            <div class="lt-title" data-va-id="title" data-va-label="Speaker / Headline">{_esc(slots['title'])}</div>
            <div class="lt-sub" data-va-id="subtitle" data-va-label="Subtitle / Designation">{_esc(slots['subtitle'])}</div>
          </div>
        </div>
        """
        js = """
        const root = document.getElementById('lt-root');
        const e = env(t, 0.50, 0.45);
        const slide = (1 - easeOut(t / 0.50)) * -80;
        root.style.opacity = e.toFixed(4);
        root.style.transform = `translate3d(${slide.toFixed(1)}px, 0, 0)`;
        """
        return _base_html(tpl["name"], body, css, js, duration_s, brandkit)

    if template_id == "reel_hook_card":
        css = """
        .hook-wrap {
          position: absolute; left: 50%; top: 15vh; width: 86vw; max-width: 960px;
          text-align: center;
          background: linear-gradient(135deg, rgba(11,17,32,0.92), rgba(15,23,42,0.88));
          border: 2px solid color-mix(in srgb, var(--va-primary) 75%, transparent);
          border-radius: 26px; padding: 30px 34px;
          box-shadow: 0 24px 60px rgba(0,0,0,0.62);
        }
        .hook-kicker {
          display: inline-block; font-family: var(--va-font-en); font-size: 20px; font-weight: 800;
          letter-spacing: 0.16em; color: #0B1120; background: var(--va-primary);
          padding: 6px 18px; border-radius: 999px; margin-bottom: 16px;
        }
        .hook-head { font-size: 52px; font-weight: 900; line-height: 1.24; color: #FFFFFF; }
        .hook-line { height: 5px; width: 120px; margin: 18px auto 14px; border-radius: 99px; background: var(--va-accent); }
        .hook-foot { font-size: 26px; font-weight: 600; color: var(--va-accent); }
        """
        body = f"""
        <div class="hook-wrap" id="hook-root" data-va-id="hook_card" data-va-label="Hook Banner" data-va-text-target="none">
          <div class="hook-kicker" data-va-id="kicker" data-va-label="Hook Kicker">{_esc(slots['kicker'])}</div>
          <div class="hook-head" data-va-id="headline" data-va-label="Hook Headline">{_esc(slots['headline'])}</div>
          <div class="hook-line" id="hook-line"></div>
          <div class="hook-foot" data-va-id="footer" data-va-label="Hook CTA">{_esc(slots['footer'])}</div>
        </div>
        """
        js = """
        const root = document.getElementById('hook-root');
        const line = document.getElementById('hook-line');
        const e = env(t, 0.35, 0.35);
        const pop = 0.86 + 0.14 * easeOut(t / 0.38);
        const lift = (1 - easeOut(t / 0.38)) * 42;
        root.style.opacity = e.toFixed(4);
        root.style.transform = `translate3d(-50%, ${lift.toFixed(1)}px, 0) scale(${pop.toFixed(4)})`;
        line.style.width = `${Math.round(180 * easeOut((t - 0.15) / 0.45))}px`;
        """
        return _base_html(tpl["name"], body, css, js, duration_s, brandkit)

    if template_id == "stat_counter_callout":
        try:
            num_val = float(str(slots.get("target_number", "100")).replace(",", ""))
        except Exception:
            num_val = 100.0
        is_int = num_val.is_integer()
        css = """
        .stat-card {
          position: absolute; right: 6vw; top: 14vh; min-width: 380px; max-width: 640px;
          background: rgba(11,17,32,0.92);
          border: 1.5px solid rgba(56,189,248,0.45);
          border-radius: 24px; padding: 26px 34px;
          box-shadow: 0 22px 54px rgba(0,0,0,0.58);
        }
        .stat-label { font-size: 24px; font-weight: 700; color: var(--va-muted); margin-bottom: 8px; }
        .stat-num {
          font-family: var(--va-font-en); font-size: 74px; font-weight: 900; line-height: 1.05;
          color: var(--va-primary); letter-spacing: -0.02em;
        }
        .stat-track { width: 100%; height: 10px; border-radius: 99px; background: rgba(255,255,255,0.12); margin: 16px 0 12px; overflow: hidden; }
        .stat-fill { height: 100%; border-radius: 99px; background: linear-gradient(90deg, var(--va-primary), var(--va-accent)); }
        .stat-cap { font-size: 22px; font-weight: 600; color: var(--va-text); }
        """
        body = f"""
        <div class="stat-card" id="stat-root" data-va-id="stat_card" data-va-label="Stat Callout Card" data-va-text-target="none">
          <div class="stat-label" data-va-id="label" data-va-label="Stat Label">{_esc(slots['label'])}</div>
          <div class="stat-num" id="stat-num" data-va-id="metric" data-va-label="Animated Number" data-va-text-target="none">{_esc(slots['prefix'])}{_esc(slots['target_number'])}{_esc(slots['suffix'])}</div>
          <div class="stat-track"><div class="stat-fill" id="stat-fill"></div></div>
          <div class="stat-cap" data-va-id="caption" data-va-label="Stat Caption">{_esc(slots['caption'])}</div>
        </div>
        """
        js = f"""
        const root = document.getElementById('stat-root');
        const numEl = document.getElementById('stat-num');
        const fill = document.getElementById('stat-fill');
        const TARGET = {num_val};
        const IS_INT = {'true' if is_int else 'false'};
        const PREFIX = {json.dumps(str(slots.get('prefix', '')))};
        const SUFFIX = {json.dumps(str(slots.get('suffix', '')))};
        const e = env(t, 0.40, 0.40);
        const k = easeOut((t - 0.15) / 1.25);
        const cur = TARGET * k;
        const fmt = IS_INT ? Math.round(cur).toLocaleString('en-US') : cur.toFixed(1);
        numEl.textContent = PREFIX + fmt + SUFFIX;
        fill.style.width = `${{(k * 100).toFixed(1)}}%`;
        root.style.opacity = e.toFixed(4);
        root.style.transform = `translate3d(${{((1 - easeOut(t / 0.42)) * 64).toFixed(1)}}px, 0, 0)`;
        """
        return _base_html(tpl["name"], body, css, js, duration_s, brandkit)

    if template_id == "quote_highlight_card":
        css = """
        .q-wrap {
          position: absolute; left: 50%; top: 50%; width: 78vw; max-width: 1120px;
          background: rgba(11,17,32,0.90);
          border-left: 8px solid var(--va-primary);
          border-radius: 22px; padding: 38px 46px;
          box-shadow: 0 26px 65px rgba(0,0,0,0.62);
        }
        .q-mark { font-family: Georgia, serif; font-size: 96px; line-height: 0.6; color: var(--va-primary); opacity: 0.85; margin-bottom: 12px; }
        .q-body { font-size: 42px; font-weight: 700; line-height: 1.38; color: #FFFFFF; }
        .q-author { font-size: 24px; font-weight: 600; color: var(--va-accent); margin-top: 22px; }
        """
        body = f"""
        <div class="q-wrap" id="q-root" data-va-id="quote_card" data-va-label="Quote Card" data-va-text-target="none">
          <div class="q-mark">“</div>
          <div class="q-body" data-va-id="quote" data-va-label="Quote Text">{_esc(slots['quote'])}</div>
          <div class="q-author" data-va-id="author" data-va-label="Quote Attribution">{_esc(slots['author'])}</div>
        </div>
        """
        js = """
        const root = document.getElementById('q-root');
        const e = env(t, 0.45, 0.45);
        const dy = (1 - easeOut(t / 0.48)) * 34;
        root.style.opacity = e.toFixed(4);
        root.style.transform = `translate3d(-50%, calc(-50% + ${dy.toFixed(1)}px), 0)`;
        """
        return _base_html(tpl["name"], body, css, js, duration_s, brandkit)

    if template_id == "floating_topic_pill":
        css = """
        .pill {
          position: absolute; left: 4vw; top: 5vh;
          display: inline-flex; align-items: center; gap: 14px;
          background: rgba(11,17,32,0.88);
          border: 1.5px solid rgba(255,255,255,0.18);
          border-radius: 999px; padding: 12px 26px 12px 14px;
          box-shadow: 0 12px 32px rgba(0,0,0,0.45);
        }
        .pill-step {
          background: var(--va-primary); color: #0B1120;
          font-family: var(--va-font-en); font-size: 20px; font-weight: 900;
          padding: 5px 14px; border-radius: 999px;
        }
        .pill-text { font-size: 26px; font-weight: 700; color: #FFFFFF; }
        """
        body = f"""
        <div class="pill" id="pill-root" data-va-id="topic_pill" data-va-label="Topic Pill" data-va-text-target="none">
          <span class="pill-step" data-va-id="step" data-va-label="Chapter Number">{_esc(slots['step'])}</span>
          <span class="pill-text" data-va-id="topic" data-va-label="Topic Label">{_esc(slots['topic'])}</span>
        </div>
        """
        js = """
        const root = document.getElementById('pill-root');
        const e = env(t, 0.35, 0.35);
        const dx = (1 - easeOut(t / 0.38)) * -40;
        root.style.opacity = e.toFixed(4);
        root.style.transform = `translate3d(${dx.toFixed(1)}px, 0, 0)`;
        """
        return _base_html(tpl["name"], body, css, js, duration_s, brandkit)

    # split_comparison_card
    css = """
    .cmp-wrap {
      position: absolute; left: 50%; top: 50%; width: 84vw; max-width: 1180px;
      background: rgba(11,17,32,0.93);
      border: 1.5px solid rgba(255,255,255,0.16);
      border-radius: 26px; padding: 30px 34px;
      box-shadow: 0 28px 70px rgba(0,0,0,0.65);
    }
    .cmp-head {
      text-align: center; font-size: 28px; font-weight: 800; color: var(--va-primary);
      letter-spacing: 0.08em; margin-bottom: 24px;
    }
    .cmp-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 22px; }
    .cmp-col { border-radius: 18px; padding: 24px 26px; }
    .cmp-left { background: rgba(239,68,68,0.14); border: 1.5px solid rgba(239,68,68,0.45); }
    .cmp-right { background: rgba(16,185,129,0.14); border: 1.5px solid rgba(16,185,129,0.50); }
    .cmp-ct { font-size: 26px; font-weight: 800; margin-bottom: 10px; }
    .cmp-left .cmp-ct { color: #FCA5A5; }
    .cmp-right .cmp-ct { color: #6EE7B7; }
    .cmp-cb { font-size: 30px; font-weight: 600; line-height: 1.35; color: #F8FAFC; }
    """
    body = f"""
    <div class="cmp-wrap" id="cmp-root" data-va-id="comparison_card" data-va-label="Comparison Card" data-va-text-target="none">
      <div class="cmp-head" data-va-id="header" data-va-label="Comparison Header">{_esc(slots['header'])}</div>
      <div class="cmp-grid">
        <div class="cmp-col cmp-left" id="cmp-left">
          <div class="cmp-ct" data-va-id="left_title" data-va-label="Left Column Title">{_esc(slots['left_title'])}</div>
          <div class="cmp-cb" data-va-id="left_body" data-va-label="Left Column Body">{_esc(slots['left_body'])}</div>
        </div>
        <div class="cmp-col cmp-right" id="cmp-right">
          <div class="cmp-ct" data-va-id="right_title" data-va-label="Right Column Title">{_esc(slots['right_title'])}</div>
          <div class="cmp-cb" data-va-id="right_body" data-va-label="Right Column Body">{_esc(slots['right_body'])}</div>
        </div>
      </div>
    </div>
    """
    js = """
    const root = document.getElementById('cmp-root');
    const left = document.getElementById('cmp-left');
    const right = document.getElementById('cmp-right');
    const e = env(t, 0.40, 0.40);
    root.style.opacity = e.toFixed(4);
    root.style.transform = `translate3d(-50%, -50%, 0) scale(${(0.92 + 0.08 * easeOut(t / 0.40)).toFixed(4)})`;
    left.style.opacity = easeOut((t - 0.12) / 0.35).toFixed(4);
    right.style.opacity = easeOut((t - 0.30) / 0.35).toFixed(4);
    """
    return _base_html(tpl["name"], body, css, js, duration_s, brandkit)


def apply_motion_template(
    project_dir: str | Path,
    template_id: str,
    *,
    params: dict[str, Any] | None = None,
    start_s: float = 0.0,
    duration_s: float | None = None,
    label: str | None = None,
    overlay_id: str | None = None,
) -> dict[str, Any]:
    """Instantiate a declarative Motion.md template inside project_dir/overlays/ and register it in project.json."""
    if template_id not in MOTION_TEMPLATES:
        raise ValueError(f"Unknown template_id {template_id!r}; available: {list(MOTION_TEMPLATES)}")
    pdir = to_container_path(str(project_dir)).resolve()
    ov_dir = pdir / "overlays"
    ov_dir.mkdir(parents=True, exist_ok=True)

    tpl = MOTION_TEMPLATES[template_id]
    dur = float(duration_s if duration_s is not None else tpl["default_duration_s"])
    oid = overlay_id or f"ov_{uuid.uuid4().hex[:6]}"
    brandkit = get_brandkit(pdir)
    merged_params = dict(tpl["slots"])
    for k, v in (params or {}).items():
        if v is not None:
            merged_params[k] = v

    html_content = build_template_html(template_id, merged_params, dur, brandkit)
    html_file = ov_dir / f"{oid}_{template_id}.html"
    html_file.write_text(html_content, encoding="utf-8")

    # Emit companion Motion.md manifest for human/agent readability (OpenMotion convention)
    motion_md = ov_dir / f"{oid}_{template_id}.motion.md"
    motion_md.write_text(
        f"# {label or tpl['name']}\n\n"
        f"- **Overlay ID:** `{oid}`\n"
        f"- **Template:** `{template_id}`\n"
        f"- **Window:** `{start_s:.2f}s` -> `{start_s + dur:.2f}s` (`{dur:.2f}s`)\n"
        f"- **BrandKit:** `{brandkit.get('name', 'Default')}`\n\n"
        f"## Editable Slots\n\n```json\n{json.dumps(merged_params, ensure_ascii=False, indent=2)}\n```\n",
        encoding="utf-8",
    )

    manifest = load_manifest(pdir)
    overlays: list[dict[str, Any]] = [o for o in (manifest.get("overlays") or []) if o.get("id") != oid]
    entry = {
        "id": oid,
        "template_id": template_id,
        "label": (label or tpl["name"]).strip(),
        "html_rel": html_file.relative_to(pdir).as_posix(),
        "motion_md_rel": motion_md.relative_to(pdir).as_posix(),
        "start_s": round(max(0.0, float(start_s)), 3),
        "duration_s": round(max(0.2, dur), 3),
        "end_s": round(max(0.0, float(start_s)) + max(0.2, dur), 3),
        "enabled": True,
        "params": merged_params,
    }
    overlays.append(entry)
    overlays.sort(key=lambda o: float(o.get("start_s", 0.0)))
    save_manifest(pdir, {"overlays": overlays})

    return {
        "ok": True,
        "overlay": entry,
        "html_file": path_info(html_file),
        "motion_md": path_info(motion_md),
    }
