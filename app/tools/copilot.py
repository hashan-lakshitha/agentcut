"""Offline Sinhala <<EN:...>> auto-wrapper and optional Gemini / OpenAI-compatible AI Co-Pilot helpers."""

from __future__ import annotations

import json
import re
from typing import Any

import requests

EXISTING_TOKEN_RE = re.compile(r"<<(?:EN|TAG):.*?>>", re.DOTALL)
# Matches contiguous ASCII/English/numeric/non-FM symbol spans (including colons, parens, %)
LATIN_SPAN_RE = re.compile(r"[A-Za-z0-9|()\[\]{}:/#$%+&](?:[A-Za-z0-9\s\-_./:+%&@#()$|\[\]{}]*[A-Za-z0-9|()\[\]{}:/#$%+&])?")


def auto_wrap_english_tokens(text: str) -> str:
    """Deterministically wrap Latin words, acronyms, numbers & non-FM symbols in <<EN:...>> while preserving Sinhala text."""
    if not text:
        return text

    def _wrap_plain(chunk: str) -> str:
        # Process line-by-line so newlines stay intact
        out_lines: list[str] = []
        for line in chunk.split("\n"):
            if not line:
                out_lines.append(line)
                continue

            def _repl(m: re.Match[str]) -> str:
                raw = m.group(0)
                lead = len(raw) - len(raw.lstrip(" "))
                trail = len(raw) - len(raw.rstrip(" "))
                core = raw.strip(" ")
                if not core:
                    return raw
                # Keep trailing plain sentence punctuation (.,?!) outside <<EN:...>> unless part of number/abbrev
                suffix = ""
                while len(core) > 1 and core[-1] in ",?!":
                    suffix = core[-1] + suffix
                    core = core[:-1]
                return (" " * lead) + f"<<EN:{core}>>" + suffix + (" " * trail)

            out_lines.append(LATIN_SPAN_RE.sub(_repl, line))
        return "\n".join(out_lines)

    out: list[str] = []
    pos = 0
    for m in EXISTING_TOKEN_RE.finditer(text):
        if m.start() > pos:
            out.append(_wrap_plain(text[pos : m.start()]))
        out.append(m.group(0))
        pos = m.end()
    if pos < len(text):
        out.append(_wrap_plain(text[pos:]))
    return "".join(out)


def _call_llm_json(
    prompt: str,
    *,
    provider: str,
    api_key: str,
    model: str,
    base_url: str = "https://api.openai.com/v1",
) -> Any:
    """Call Gemini REST or OpenAI-compatible chat completions API and parse JSON response."""
    if not api_key or not api_key.strip():
        raise ValueError("AI API key is not configured. Add a Gemini or OpenAI key in Settings.")

    prov = (provider or "gemini").strip().lower()
    if prov == "gemini":
        mdl = (model or "gemini-2.5-flash").strip()
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent"
        resp = requests.post(
            url,
            params={"key": api_key.strip()},
            json={
                "contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {
                    "temperature": 0.2,
                    "responseMimeType": "application/json",
                },
            },
            timeout=90,
        )
        resp.raise_for_status()
        data = resp.json()
        raw_txt = data["candidates"][0]["content"]["parts"][0]["text"]
    else:
        mdl = (model or "gpt-4o-mini").strip()
        ep = (base_url or "https://api.openai.com/v1").rstrip("/") + "/chat/completions"
        resp = requests.post(
            ep,
            headers={"Authorization": f"Bearer {api_key.strip()}", "Content-Type": "application/json"},
            json={
                "model": mdl,
                "temperature": 0.2,
                "response_format": {"type": "json_object"},
                "messages": [
                    {"role": "system", "content": "You are a precise Sri Lankan Sinhala/Tamil/English video editing assistant. Return strictly valid JSON."},
                    {"role": "user", "content": prompt},
                ],
            },
            timeout=90,
        )
        resp.raise_for_status()
        data = resp.json()
        raw_txt = data["choices"][0]["message"]["content"]

    cleaned = raw_txt.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```[a-zA-Z]*\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    return json.loads(cleaned)


def ai_clean_captions(
    events: list[dict[str, Any]],
    *,
    language: str = "si",
    wrap_en_for_fm: bool = True,
    provider: str = "gemini",
    api_key: str = "",
    model: str = "gemini-2.5-flash",
    base_url: str = "https://api.openai.com/v1",
) -> dict[str, Any]:
    """Use optional LLM to fix Sinhala/Tamil/English ASR typos while preserving exact start/end timestamps."""
    compact = [{"i": idx, "text": str(ev.get("text", ""))} for idx, ev in enumerate(events)]
    fm_rule = (
        "Wrap every English word, acronym (IMF, COPE, Clean Sri Lanka), number, and colon/symbol in <<EN:...>> tags."
        if wrap_en_for_fm
        else "Keep natural clean Unicode text without <<EN:...>> tags."
    )
    prompt = (
        f"Clean and proofread these {language} video caption lines transcribed from speech. "
        f"Fix obvious ASR spelling/spacing mistakes and Sri Lankan proper nouns while keeping meaning identical and concise (1-2 short lines per cue). "
        f"{fm_rule}\n"
        f'Return JSON object: {{"items": [{{"i": 0, "text": "..."}}]}} with the exact same count and indices.\n\n'
        f"Input:\n{json.dumps(compact, ensure_ascii=False)}"
    )
    parsed = _call_llm_json(prompt, provider=provider, api_key=api_key, model=model, base_url=base_url)
    items = parsed.get("items") if isinstance(parsed, dict) else parsed
    if not isinstance(items, list):
        raise ValueError("AI returned unexpected caption JSON format.")

    by_idx = {int(it["i"]): str(it["text"]) for it in items if isinstance(it, dict) and "i" in it and "text" in it}
    updated: list[dict[str, Any]] = []
    changed = 0
    for idx, ev in enumerate(events):
        copy_ev = dict(ev)
        if idx in by_idx:
            new_txt = by_idx[idx].strip()
            if wrap_en_for_fm:
                new_txt = auto_wrap_english_tokens(new_txt)
            if new_txt != str(ev.get("text", "")):
                changed += 1
            copy_ev["text"] = new_txt
        updated.append(copy_ev)
    return {"ok": True, "changed": changed, "events": updated}


def ai_pick_highlights(
    candidates: list[dict[str, Any]],
    *,
    max_picks: int = 4,
    provider: str = "gemini",
    api_key: str = "",
    model: str = "gemini-2.5-flash",
    base_url: str = "https://api.openai.com/v1",
) -> dict[str, Any]:
    """Use optional LLM to select the strongest viral reels and write punchy Sinhala/English hook titles."""
    prompt = (
        f"You are a viral Sri Lankan short-form video producer. Review these ranked highlight candidates and pick up to {max_picks} "
        "strongest clips with sharp 0-3s hooks, clean debate/story arcs, and high engagement potential.\n"
        'Return JSON object: {"picks": [{"rank": 1, "name": "short_slug", "hook_title": "Catchy Sinhala/English hook", "reason": "Why viral", "start": 12.0, "end": 65.0}]}.\n\n'
        f"Candidates:\n{json.dumps(candidates, ensure_ascii=False)}"
    )
    parsed = _call_llm_json(prompt, provider=provider, api_key=api_key, model=model, base_url=base_url)
    picks = parsed.get("picks") if isinstance(parsed, dict) else parsed
    if not isinstance(picks, list):
        raise ValueError("AI returned unexpected highlight picks JSON.")
    return {"ok": True, "picks": picks[:max_picks]}
