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
    "animated_bar_chart": {
        "id": "animated_bar_chart",
        "name": "Animated Data Bar Chart",
        "category": "data_viz",
        "description": "Spring-animated 4-column broadcast bar chart with glowing caps & live numeric count-up for budgets, GDP, or poll stats.",
        "supported_aspects": ["16:9", "9:16", "1:1"],
        "default_duration_s": 6.0,
        "slots": {
            "title": "ජාතික වර්ධන දත්ත (2023–2026)",
            "subtitle": "ප්‍රතිශතාත්මක සංසන්දනය | LIVE DATA",
            "bars": "2023:32, 2024:54, 2025:76, 2026:94",
            "unit": "%",
        },
    },
    "kinetic_sinhala_hook": {
        "id": "kinetic_sinhala_hook",
        "name": "Kinetic Word-Slam Typography",
        "category": "social_reel",
        "description": "High-retention word-by-word kinetic slam typography engineered for faceless Reels, Shorts & explosive 0-3s hooks.",
        "supported_aspects": ["9:16", "16:9", "1:1"],
        "default_duration_s": 4.5,
        "slots": {
            "kicker": "MUST WATCH · 2026",
            "text": "ඇත්තටම මේ අලුත් වෙනස රටම හොල්ලනවා!",
            "accent_word": "වෙනස",
            "subtext": "AgentCut Motion Studio",
        },
    },
    "social_comment_popup": {
        "id": "social_comment_popup",
        "name": "Social Comment Reply Card",
        "category": "social_reel",
        "description": "Glassmorphic Facebook/YouTube viewer comment popup with avatar monogram, verified pill & spring bounce entrance.",
        "supported_aspects": ["9:16", "16:9", "1:1"],
        "default_duration_s": 5.0,
        "slots": {
            "author": "Kasun Perera",
            "handle": "@kasun_lk · Top Fan",
            "comment": "මේක ඇත්තටම සුපිරි පැහැදිලි කිරීමක්! තව මේ වගේ වීඩියෝ දාන්න 🔥",
            "likes": "2.4K",
        },
    },
    "breaking_news_ticker": {
        "id": "breaking_news_ticker",
        "name": "Breaking News Live Ticker",
        "category": "broadcast",
        "description": "Broadcast TV bottom breaking-news ticker with pulsing LIVE dot, category pill & jitter-free t-driven marquee.",
        "supported_aspects": ["16:9", "9:16"],
        "default_duration_s": 8.0,
        "slots": {
            "tag": "BREAKING",
            "headline": "විශේෂ ප්‍රවෘත්ති: ඩිජිටල් ආර්ථික ප්‍රතිසංස්කරණ පනත සම්මතයි  •  Clean Sri Lanka නව ව්‍යාපෘති ඇරඹේ  •  තාක්ෂණ අපනයන 34% කින් ඉහළට",
        },
    },
    "three_d_stat_pillar": {
        "id": "three_d_stat_pillar",
        "name": "3D Rotating Stat Monolith",
        "category": "3d",
        "description": "True 3D perspective glass monolith with rotating 3D wireframe globe canvas, specular sweep & glowing KPI counter.",
        "supported_aspects": ["9:16", "16:9", "1:1"],
        "default_duration_s": 6.0,
        "slots": {
            "kicker": "3D ANALYTICS · 2026",
            "metric": "Rs. 450B",
            "headline": "ඩිජිටල් ආර්ථික ඉලක්කය",
            "caption": "පසුගිය වසරට වඩා +34% වර්ධනයක්",
        },
    },
    "three_d_phone_showcase": {
        "id": "three_d_phone_showcase",
        "name": "3D Smartphone Showcase",
        "category": "3d",
        "description": "Deterministic 3D orbiting smartphone mockup with floating notification card, studio rim glow & editable screen headline.",
        "supported_aspects": ["9:16", "16:9", "1:1"],
        "default_duration_s": 6.0,
        "slots": {
            "app_name": "AGENTCUT STUDIO",
            "screen_title": "AI වීඩියෝ එඩිටින් තත්පර 60න්!",
            "screen_sub": "Sinhala · Tamil · English Auto Captions & 3D Motion",
            "badge": "LIVE DEMO 2026",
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
  const easeOutBack = (x, s = 1.55) => {{ const c = clamp(x) - 1; return 1 + (s + 1) * Math.pow(c, 3) + s * Math.pow(c, 2); }};
  const spring = (t, stiffness = 170, damping = 16) => {{
    const s = Math.max(0, Number(t || 0));
    if (s <= 0) return 0;
    const w0 = Math.sqrt(stiffness);
    const zeta = damping / (2 * w0);
    if (zeta < 1) {{
      const wd = w0 * Math.sqrt(1 - zeta * zeta);
      return 1 - Math.exp(-zeta * w0 * s) * (Math.cos(wd * s) + (zeta * w0 / wd) * Math.sin(wd * s));
    }}
    return 1 - Math.exp(-w0 * s) * (1 + w0 * s);
  }};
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

    if template_id == "split_comparison_card":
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

    if template_id == "animated_bar_chart":
        raw_bars = [item.strip() for item in str(slots.get("bars", "")).split(",") if ":" in item]
        parsed: list[tuple[str, float]] = []
        for item in raw_bars[:6]:
            lbl, val_s = item.split(":", 1)
            try:
                val = max(0.0, float(val_s.strip()))
            except ValueError:
                val = 50.0
            parsed.append((lbl.strip(), val))
        if not parsed:
            parsed = [("2023", 32.0), ("2024", 54.0), ("2025", 76.0), ("2026", 94.0)]
        max_v = max(v for _, v in parsed) or 100.0
        unit = _esc(slots.get("unit", "%"))
        cols_html = []
        for idx, (lbl, val) in enumerate(parsed):
            pct = max(8.0, min(100.0, (val / max_v) * 100.0))
            cols_html.append(
                f'<div class="bar-col">'
                f'  <div class="bar-val" id="bv-{idx}">0{unit}</div>'
                f'  <div class="bar-track"><div class="bar-fill" id="bf-{idx}" data-pct="{pct:.2f}" data-val="{val:.2f}"></div></div>'
                f'  <div class="bar-lbl">{_esc(lbl)}</div>'
                f'</div>'
            )
        css = """
    .chart-card {
      position: absolute; left: 50%; top: 50%; width: min(86vw, 980px);
      transform: translate(-50%, -50%);
      background: linear-gradient(155deg, rgba(11,17,32,0.95), rgba(15,23,42,0.90));
      border: 1.5px solid rgba(56,189,248,0.35);
      border-radius: 28px; padding: 34px 40px;
      box-shadow: 0 32px 80px rgba(0,0,0,0.68), inset 0 1px 0 rgba(255,255,255,0.12);
    }
    .chart-sub { font-size: 18px; font-weight: 800; letter-spacing: 0.14em; color: var(--va-accent); text-transform: uppercase; margin-bottom: 6px; }
    .chart-title { font-size: 38px; font-weight: 800; color: var(--va-text); margin-bottom: 28px; }
    .chart-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(110px, 1fr)); gap: 26px; align-items: end; height: 320px; padding-top: 24px; border-bottom: 2px solid rgba(255,255,255,0.14); }
    .bar-col { display: flex; flex-direction: column; align-items: center; height: 100%; justify-content: flex-end; gap: 10px; }
    .bar-val { font-family: var(--va-font-en); font-size: 28px; font-weight: 900; color: var(--va-primary); font-variant-numeric: tabular-nums; }
    .bar-track { width: 72%; height: 220px; display: flex; align-items: flex-end; background: rgba(255,255,255,0.04); border-radius: 14px 14px 4px 4px; overflow: hidden; }
    .bar-fill { width: 100%; height: 0%; border-radius: 14px 14px 4px 4px; background: linear-gradient(180deg, var(--va-primary), var(--va-accent)); box-shadow: 0 0 28px rgba(56,189,248,0.45); }
    .bar-lbl { font-size: 22px; font-weight: 700; color: var(--va-muted); padding: 10px 0 4px; }
    """
        body = f"""
    <div class="chart-card" id="chart-root" data-va-id="bar_chart" data-va-label="Bar Chart Card" data-va-text-target="none">
      <div class="chart-sub" data-va-id="subtitle" data-va-label="Chart Subtitle">{_esc(slots['subtitle'])}</div>
      <div class="chart-title" data-va-id="title" data-va-label="Chart Title">{_esc(slots['title'])}</div>
      <div class="chart-grid">{''.join(cols_html)}</div>
    </div>
    """
        js = f"""
    const root = document.getElementById('chart-root');
    const e = env(t, 0.42, 0.42);
    const sc = 0.90 + 0.10 * spring(t, 180, 18);
    root.style.opacity = e.toFixed(4);
    root.style.transform = `translate3d(-50%, -50%, 0) scale(${{sc.toFixed(4)}})`;
    const unit = {json.dumps(slots.get('unit', '%'))};
    const count = {len(parsed)};
    for (let i = 0; i < count; i++) {{
      const fill = document.getElementById('bf-' + i);
      const valEl = document.getElementById('bv-' + i);
      const p = clamp(spring(Math.max(0, t - 0.18 - i * 0.14), 140, 16), 0, 1.06);
      const targetPct = parseFloat(fill.dataset.pct || '50');
      const targetVal = parseFloat(fill.dataset.val || '50');
      fill.style.height = (Math.min(100, targetPct * p)).toFixed(2) + '%';
      const curNum = Math.round(targetVal * clamp(p, 0, 1));
      valEl.textContent = curNum + unit;
    }}
    """
        return _base_html(tpl["name"], body, css, js, duration_s, brandkit)

    if template_id == "kinetic_sinhala_hook":
        words = [w for w in str(slots.get("text", "")).split() if w]
        accent = str(slots.get("accent_word", "")).strip()
        word_spans = []
        for idx, w in enumerate(words):
            is_hi = bool(accent and accent in w)
            cls = "kw kw-hi" if is_hi else "kw"
            word_spans.append(f'<span class="{cls}" id="kw-{idx}">{_esc(w)}</span>')
        css = """
    .kin-bg {
      position: absolute; inset: 0;
      background-image: radial-gradient(rgba(56,189,248,0.16) 1.5px, transparent 1.5px);
      background-size: 42px 42px;
      mask-image: radial-gradient(circle at 50% 50%, black 25%, transparent 78%);
    }
    .kin-wrap {
      position: absolute; left: 50%; top: 50%; width: min(88vw, 1020px);
      transform: translate(-50%, -50%); text-align: center;
    }
    .kin-kicker {
      display: inline-block; padding: 10px 24px; border-radius: 999px;
      background: rgba(56,189,248,0.18); border: 1.5px solid rgba(56,189,248,0.55);
      color: var(--va-accent); font-family: var(--va-font-en); font-size: 22px; font-weight: 900; letter-spacing: 0.16em;
      margin-bottom: 26px;
    }
    .kin-words {
      display: flex; flex-wrap: wrap; justify-content: center; gap: 14px 18px;
      font-size: clamp(48px, 6.2vw, 84px); font-weight: 900; line-height: 1.2;
      text-shadow: 0 12px 38px rgba(0,0,0,0.75);
    }
    .kw { display: inline-block; padding: 4px 10px; border-radius: 14px; color: #FFFFFF; opacity: 0; }
    .kw-hi { background: var(--va-primary); color: #0B1120; text-shadow: none; box-shadow: 0 14px 36px rgba(245,176,65,0.45); }
    .kin-sub { margin-top: 28px; font-size: 24px; font-weight: 600; color: var(--va-muted); letter-spacing: 0.06em; }
    """
        body = f"""
    <div class="kin-bg" id="kin-bg"></div>
    <div class="kin-wrap" id="kin-root" data-va-id="kinetic_card" data-va-label="Kinetic Hook" data-va-text-target="none">
      <div class="kin-kicker" data-va-id="kicker" data-va-label="Kicker Badge">{_esc(slots['kicker'])}</div>
      <div class="kin-words" data-va-id="headline" data-va-label="Kinetic Words">{''.join(word_spans)}</div>
      <div class="kin-sub" data-va-id="subtext" data-va-label="Subtext">{_esc(slots['subtext'])}</div>
    </div>
    """
        js = f"""
    const root = document.getElementById('kin-root');
    const bg = document.getElementById('kin-bg');
    const e = env(t, 0.25, 0.38);
    root.style.opacity = e.toFixed(4);
    bg.style.opacity = (0.75 * e).toFixed(4);
    bg.style.transform = `translate3d(0, ${{(t * -18).toFixed(1)}}px, 0)`;
    const n = {len(words)};
    for (let i = 0; i < n; i++) {{
      const el = document.getElementById('kw-' + i);
      if (!el) continue;
      const dt = t - 0.12 - i * 0.14;
      const p = clamp(spring(dt, 240, 17), 0, 1.15);
      el.style.opacity = clamp(dt / 0.12, 0, 1).toFixed(4);
      el.style.transform = `translate3d(0, ${{((1 - p) * 44).toFixed(1)}}px, 0) scale(${{(0.72 + 0.28 * p).toFixed(4)}})`;
    }}
    """
        return _base_html(tpl["name"], body, css, js, duration_s, brandkit)

    if template_id == "social_comment_popup":
        author = str(slots.get("author", "User"))
        initials = "".join(p[0].upper() for p in author.split()[:2]) or "U"
        css = """
    .sc-card {
      position: absolute; left: 50%; top: 24%; width: min(84vw, 760px);
      transform: translate(-50%, -50%);
      background: rgba(15,23,42,0.92);
      border: 1.5px solid rgba(255,255,255,0.18);
      border-radius: 26px; padding: 26px 30px;
      box-shadow: 0 28px 70px rgba(0,0,0,0.62);
      backdrop-filter: blur(18px);
    }
    .sc-top { display: flex; align-items: center; gap: 16px; margin-bottom: 14px; }
    .sc-av {
      width: 58px; height: 58px; border-radius: 999px;
      background: linear-gradient(135deg, var(--va-accent), var(--va-primary));
      display: flex; align-items: center; justify-content: center;
      font-family: var(--va-font-en); font-size: 24px; font-weight: 900; color: #0B1120;
    }
    .sc-name { font-size: 24px; font-weight: 800; color: #FFFFFF; }
    .sc-handle { font-size: 16px; color: var(--va-accent); font-weight: 600; }
    .sc-body { font-size: 32px; font-weight: 700; line-height: 1.35; color: #F8FAFC; }
    .sc-foot { margin-top: 16px; display: flex; align-items: center; gap: 14px; font-size: 18px; font-weight: 700; color: var(--va-primary); }
    """
        body = f"""
    <div class="sc-card" id="sc-root" data-va-id="comment_card" data-va-label="Social Comment" data-va-text-target="none">
      <div class="sc-top">
        <div class="sc-av">{_esc(initials)}</div>
        <div>
          <div class="sc-name" data-va-id="author" data-va-label="Comment Author">{_esc(author)}</div>
          <div class="sc-handle" data-va-id="handle" data-va-label="Author Handle">{_esc(slots['handle'])}</div>
        </div>
      </div>
      <div class="sc-body" data-va-id="comment" data-va-label="Comment Text">{_esc(slots['comment'])}</div>
      <div class="sc-foot">
        <span data-va-id="likes" data-va-label="Reaction Count">❤️ {_esc(slots['likes'])}</span>
        <span style="color:var(--va-muted);font-weight:500;">· Replying to comment</span>
      </div>
    </div>
    """
        js = """
    const root = document.getElementById('sc-root');
    const e = env(t, 0.35, 0.35);
    const p = spring(t, 210, 16);
    const ty = (1 - p) * -40;
    root.style.opacity = e.toFixed(4);
    root.style.transform = `translate3d(-50%, calc(-50% + ${ty.toFixed(1)}px), 0) scale(${(0.84 + 0.16 * p).toFixed(4)})`;
    """
        return _base_html(tpl["name"], body, css, js, duration_s, brandkit)

    if template_id == "breaking_news_ticker":
        css = """
    .tk-bar {
      position: absolute; left: 0; right: 0; bottom: 4.5%; height: 78px;
      display: flex; align-items: center; overflow: hidden;
      background: linear-gradient(90deg, rgba(11,17,32,0.96), rgba(15,23,42,0.92));
      border-top: 3px solid var(--va-danger);
      border-bottom: 1.5px solid rgba(255,255,255,0.12);
      box-shadow: 0 -10px 40px rgba(0,0,0,0.55);
    }
    .tk-tag {
      flex-shrink: 0; height: 100%; padding: 0 28px;
      display: flex; align-items: center; gap: 12px;
      background: var(--va-danger); color: #FFFFFF;
      font-family: var(--va-font-en); font-size: 24px; font-weight: 900; letter-spacing: 0.12em;
      z-index: 2;
    }
    .tk-dot { width: 12px; height: 12px; border-radius: 999px; background: #FFFFFF; }
    .tk-track { flex: 1; overflow: hidden; white-space: nowrap; position: relative; }
    .tk-text {
      display: inline-block; padding-left: 36px;
      font-size: 30px; font-weight: 700; color: #F8FAFC; white-space: nowrap;
    }
    """
        body = f"""
    <div class="tk-bar" id="tk-root" data-va-id="ticker_bar" data-va-label="News Ticker Bar" data-va-text-target="none">
      <div class="tk-tag"><span class="tk-dot" id="tk-dot"></span><span data-va-id="tag" data-va-label="Ticker Tag">{_esc(slots['tag'])}</span></div>
      <div class="tk-track">
        <div class="tk-text" id="tk-text" data-va-id="headline" data-va-label="Ticker Headline">{_esc(slots['headline'])} &nbsp;&nbsp; • &nbsp;&nbsp; {_esc(slots['headline'])}</div>
      </div>
    </div>
    """
        js = """
    const root = document.getElementById('tk-root');
    const dot = document.getElementById('tk-dot');
    const txt = document.getElementById('tk-text');
    const e = env(t, 0.35, 0.35);
    root.style.opacity = e.toFixed(4);
    root.style.transform = `translate3d(0, ${((1 - easeOut(t / 0.35)) * 84).toFixed(1)}px, 0)`;
    dot.style.opacity = (0.35 + 0.65 * Math.abs(Math.sin(t * 5.0))).toFixed(3);
    const shift = (t * 165) % Math.max(600, txt.scrollWidth / 2);
    txt.style.transform = `translate3d(${(-shift).toFixed(1)}px, 0, 0)`;
    """
        return _base_html(tpl["name"], body, css, js, duration_s, brandkit)

    if template_id == "three_d_stat_pillar":
        css = """
    .td-scene {
      position: absolute; inset: 0;
      display: flex; align-items: center; justify-content: center;
      perspective: 1300px;
    }
    #td-globe {
      position: absolute; inset: 0; width: 100%; height: 100%; pointer-events: none;
    }
    .td-card {
      position: relative; width: min(82vw, 760px);
      transform-style: preserve-3d;
      background: linear-gradient(145deg, rgba(15,23,42,0.92), rgba(11,17,32,0.88));
      border: 2px solid rgba(56,189,248,0.45);
      border-radius: 32px; padding: 44px 48px; text-align: center;
      box-shadow: 0 40px 90px rgba(0,0,0,0.72), 0 0 60px rgba(56,189,248,0.22);
    }
    .td-kicker {
      display: inline-block; transform: translateZ(36px);
      padding: 8px 20px; border-radius: 999px;
      background: rgba(245,176,65,0.18); border: 1px solid rgba(245,176,65,0.6);
      color: var(--va-primary); font-family: var(--va-font-en); font-size: 18px; font-weight: 800; letter-spacing: 0.16em;
    }
    .td-metric {
      transform: translateZ(65px); margin-top: 20px;
      font-family: var(--va-font-en); font-size: clamp(64px, 8vw, 118px); font-weight: 900; line-height: 1.02;
      background: linear-gradient(135deg, #FFFFFF 20%, var(--va-primary) 85%);
      -webkit-background-clip: text; color: transparent;
      filter: drop-shadow(0 16px 28px rgba(0,0,0,0.55));
    }
    .td-head { transform: translateZ(42px); margin-top: 16px; font-size: 38px; font-weight: 800; color: #F8FAFC; }
    .td-cap { transform: translateZ(26px); margin-top: 10px; font-size: 22px; color: var(--va-accent); font-weight: 600; }
    """
        body = f"""
    <div class="td-scene">
      <canvas id="td-globe"></canvas>
      <div class="td-card" id="td-card" data-va-id="three_d_card" data-va-label="3D Stat Monolith" data-va-text-target="none">
        <div class="td-kicker" data-va-id="kicker" data-va-label="3D Kicker">{_esc(slots['kicker'])}</div>
        <div class="td-metric" data-va-id="metric" data-va-label="3D Metric">{_esc(slots['metric'])}</div>
        <div class="td-head" data-va-id="headline" data-va-label="3D Headline">{_esc(slots['headline'])}</div>
        <div class="td-cap" data-va-id="caption" data-va-label="3D Caption">{_esc(slots['caption'])}</div>
      </div>
    </div>
    """
        js = """
    const card = document.getElementById('td-card');
    const cvs = document.getElementById('td-globe');
    const w = window.innerWidth || 1920, h = window.innerHeight || 1080;
    if (cvs.width !== w || cvs.height !== h) { cvs.width = w; cvs.height = h; }
    const ctx = cvs.getContext('2d');
    ctx.clearRect(0, 0, w, h);
    const e = env(t, 0.45, 0.45);

    const cx = w * 0.5, cy = h * 0.5, R = Math.min(w, h) * 0.40;
    ctx.save();
    ctx.globalAlpha = 0.42 * e;
    ctx.strokeStyle = getComputedStyle(document.documentElement).getPropertyValue('--va-accent').trim() || '#38BDF8';
    ctx.lineWidth = 2;
    for (let ring = 0; ring < 3; ring++) {
      ctx.beginPath();
      const tilt = 0.45 + ring * 0.42;
      const rotY = t * (0.55 + ring * 0.18) + ring * 1.1;
      for (let i = 0; i <= 72; i++) {
        const a = (i / 72) * Math.PI * 2;
        let x = Math.cos(a) * R, y = Math.sin(a) * R * Math.cos(tilt), z = Math.sin(a) * R * Math.sin(tilt);
        const rx = x * Math.cos(rotY) - z * Math.sin(rotY);
        const rz = x * Math.sin(rotY) + z * Math.cos(rotY);
        const persp = 900 / (900 - rz);
        const px = cx + rx * persp, py = cy + y * persp;
        if (i === 0) ctx.moveTo(px, py); else ctx.lineTo(px, py);
      }
      ctx.stroke();
    }
    ctx.restore();

    const p = spring(t, 130, 15);
    const ry = Math.sin(t * 0.9) * 14 + (1 - p) * -28;
    const rx = Math.cos(t * 0.7) * 7 + (1 - p) * 14;
    card.style.opacity = e.toFixed(4);
    card.style.transform = `scale(${(0.84 + 0.16 * p).toFixed(4)}) rotateY(${ry.toFixed(2)}deg) rotateX(${rx.toFixed(2)}deg)`;
    """
        return _base_html(tpl["name"], body, css, js, duration_s, brandkit)

    # 12th template: three_d_phone_showcase
    css = """
    .ph-scene {
      position: absolute; inset: 0;
      display: flex; align-items: center; justify-content: center;
      perspective: 1500px;
    }
    .ph-glow {
      position: absolute; width: 520px; height: 520px; border-radius: 999px;
      background: radial-gradient(circle, rgba(56,189,248,0.34), rgba(245,176,65,0.14) 45%, transparent 72%);
      filter: blur(24px);
    }
    .ph-body {
      position: relative; width: 390px; height: 760px;
      transform-style: preserve-3d;
      border-radius: 52px; padding: 16px;
      background: linear-gradient(145deg, #27272A, #09090B);
      border: 3px solid rgba(255,255,255,0.22);
      box-shadow: 0 46px 100px rgba(0,0,0,0.82), inset 0 0 0 2px rgba(255,255,255,0.08);
    }
    .ph-screen {
      width: 100%; height: 100%; border-radius: 38px; overflow: hidden;
      background: linear-gradient(175deg, #0F172A 0%, #090D18 100%);
      display: flex; flex-direction: column; justify-content: space-between; padding: 34px 26px;
      position: relative;
    }
    .ph-notch { width: 112px; height: 26px; border-radius: 999px; background: #000000; margin: 0 auto 24px; }
    .ph-app { font-family: var(--va-font-en); font-size: 16px; font-weight: 900; letter-spacing: 0.18em; color: var(--va-accent); text-align: center; }
    .ph-title { font-size: 40px; font-weight: 900; line-height: 1.22; color: #FFFFFF; text-align: center; margin-top: 28px; }
    .ph-sub { font-size: 20px; line-height: 1.45; color: var(--va-muted); text-align: center; margin-top: 16px; }
    .ph-pill {
      transform: translateZ(48px);
      margin-top: auto; padding: 14px 20px; border-radius: 18px; text-align: center;
      background: linear-gradient(135deg, var(--va-primary), #F97316);
      color: #0B1120; font-family: var(--va-font-en); font-size: 18px; font-weight: 900; letter-spacing: 0.1em;
      box-shadow: 0 18px 40px rgba(245,176,65,0.45);
    }
    """
    body = f"""
    <div class="ph-scene">
      <div class="ph-glow" id="ph-glow"></div>
      <div class="ph-body" id="ph-body" data-va-id="phone_mockup" data-va-label="3D Phone Mockup" data-va-text-target="none">
        <div class="ph-screen">
          <div>
            <div class="ph-notch"></div>
            <div class="ph-app" data-va-id="app_name" data-va-label="App Brand">{_esc(slots['app_name'])}</div>
            <div class="ph-title" data-va-id="screen_title" data-va-label="Screen Headline">{_esc(slots['screen_title'])}</div>
            <div class="ph-sub" data-va-id="screen_sub" data-va-label="Screen Subtitle">{_esc(slots['screen_sub'])}</div>
          </div>
          <div class="ph-pill" data-va-id="badge" data-va-label="CTA Pill">{_esc(slots['badge'])}</div>
        </div>
      </div>
    </div>
    """
    js = """
    const phone = document.getElementById('ph-body');
    const glow = document.getElementById('ph-glow');
    const e = env(t, 0.45, 0.45);
    const p = spring(t, 125, 15);
    const rotY = Math.sin(t * 0.85) * 20 + (1 - p) * -42;
    const rotX = 6 + Math.cos(t * 0.65) * 6;
    const floatY = Math.sin(t * 1.8) * 10 + (1 - p) * 60;
    const fit = Math.min(1, (window.innerHeight * 0.82) / 760);
    phone.style.opacity = e.toFixed(4);
    phone.style.transform = `translate3d(0, ${floatY.toFixed(1)}px, 0) scale(${(fit * (0.86 + 0.14 * p)).toFixed(4)}) rotateY(${rotY.toFixed(2)}deg) rotateX(${rotX.toFixed(2)}deg)`;
    glow.style.opacity = (0.85 * e).toFixed(4);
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
