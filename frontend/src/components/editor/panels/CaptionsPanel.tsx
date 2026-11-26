import { useState } from "react";
import { CheckCircle2, Plus, Sparkles, Subtitles, Wand2 } from "lucide-react";
import { api } from "../../../api";
import type { CaptionEvent } from "../../../types";

interface Props {
  projectId: string;
  width: number;
  height: number;
  events: CaptionEvent[];
  hasTranscript: boolean;
  proofUrl: string | null;
  onChangeEvents: (next: CaptionEvent[]) => void;
  onLoadTranscript: () => void;
  onSelectCaption: (idx: number) => void;
  onSeek: (sec: number) => void;
  onBuilt: (assRel: string, proofUrl: string | null) => void;
  onNotify: (msg: string, kind?: "ok" | "err") => void;
}

export function CaptionsPanel({
  projectId,
  width,
  height,
  events,
  hasTranscript,
  proofUrl,
  onChangeEvents,
  onLoadTranscript,
  onSelectCaption,
  onSeek,
  onBuilt,
  onNotify,
}: Props) {
  const [engine, setEngine] = useState<"fm" | "unicode">("fm");
  const [mode, setMode] = useState<"phrase" | "karaoke">("karaoke");
  const [lang, setLang] = useState<"si" | "ta" | "en">("si");
  const [preset, setPreset] = useState<"broadcast_16_9" | "reel_9_16">(height > width ? "reel_9_16" : "broadcast_16_9");
  const [busy, setBusy] = useState<string | null>(null);

  const buildAss = async () => {
    if (!events.length) {
      onNotify("Load from transcript or add a cue first.", "err");
      return;
    }
    setBusy("build");
    try {
      const res = await api.buildCaptions(projectId, {
        engine,
        mode,
        language: lang,
        preset,
        font_file: "FMRashmee x.ttf",
        width: width || 1920,
        height: height || 1080,
        events,
      });
      onBuilt(res.ass_rel_path, res.proof_url ? `${res.proof_url}?t=${Date.now()}` : null);
      onNotify(`Built ${engine.toUpperCase()} ${mode} captions (.ass + glyph proof)!`, "ok");
    } catch (e: any) {
      onNotify(e.message, "err");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="flex h-10 shrink-0 items-center justify-between border-b border-white/[0.06] px-3">
        <span className="flex items-center gap-1.5 text-xs font-semibold text-zinc-200">
          <Subtitles className="h-3.5 w-3.5 text-[#2EA8FF]" /> Captions ({events.length})
        </span>
        <button
          onClick={() =>
            onChangeEvents([
              ...events,
              {
                start: events.length ? Number((events[events.length - 1].end + 0.1).toFixed(2)) : 0.2,
                end: events.length ? Number((events[events.length - 1].end + 2.5).toFixed(2)) : 2.5,
                style: "Main",
                text: "නව උපසිරැසි පේළිය",
              },
            ])
          }
          className="rounded p-1 text-zinc-400 hover:bg-white/5 hover:text-white"
          title="Add caption cue"
        >
          <Plus className="h-3.5 w-3.5" />
        </button>
      </div>

      <div className="flex-1 space-y-2.5 overflow-y-auto p-3 text-xs">
        {/* Engine / Mode / Preset */}
        <div className="grid grid-cols-2 gap-1.5 rounded-xl border border-white/[0.07] bg-[#0D0D0F] p-2">
          <select
            value={engine}
            onChange={(e) => setEngine(e.target.value as any)}
            className="rounded-md border border-white/10 bg-[#141416] px-2 py-1 text-[11px] text-white"
          >
            <option value="fm">FM Sinhala (FMRashmee)</option>
            <option value="unicode">Unicode (SI / TA / EN)</option>
          </select>
          <select
            value={mode}
            onChange={(e) => setMode(e.target.value as any)}
            className="rounded-md border border-white/10 bg-[#141416] px-2 py-1 text-[11px] text-white"
          >
            <option value="karaoke">Karaoke Word-Pop</option>
            <option value="phrase">Clean Phrase</option>
          </select>
          <select
            value={lang}
            onChange={(e) => setLang(e.target.value as any)}
            className="rounded-md border border-white/10 bg-[#141416] px-2 py-1 text-[11px] text-white"
          >
            <option value="si">Sinhala (si)</option>
            <option value="ta">Tamil (ta)</option>
            <option value="en">English (en)</option>
          </select>
          <select
            value={preset}
            onChange={(e) => setPreset(e.target.value as any)}
            className="rounded-md border border-white/10 bg-[#141416] px-2 py-1 text-[11px] text-white"
          >
            <option value="broadcast_16_9">16:9 Broadcast</option>
            <option value="reel_9_16">9:16 Social Reel</option>
          </select>
        </div>

        {/* Quick Actions */}
        <div className="flex flex-wrap gap-1.5">
          {hasTranscript && (
            <button
              onClick={onLoadTranscript}
              className="flex-1 rounded-lg border border-white/10 bg-[#1B1B1E] px-2 py-1.5 text-[10px] font-medium text-zinc-200 hover:bg-zinc-800"
            >
              Load Transcript
            </button>
          )}
          {engine === "fm" && events.length > 0 && (
            <button
              disabled={busy !== null}
              onClick={async () => {
                setBusy("wrap");
                try {
                  const r = await api.autoWrapEnglish(events);
                  onChangeEvents(r.events);
                  onNotify("Auto-wrapped English/numbers in <<EN:...>> tags.", "ok");
                } finally {
                  setBusy(null);
                }
              }}
              className="rounded-lg border border-white/10 bg-[#1B1B1E] px-2 py-1.5 text-[10px] font-medium text-amber-300 hover:bg-zinc-800"
            >
              &lt;&lt;EN&gt;&gt; Wrap
            </button>
          )}
          {events.length > 0 && (
            <button
              disabled={busy !== null}
              onClick={async () => {
                setBusy("clean");
                try {
                  const r = await api.aiCleanCaptions(events, lang, engine === "fm");
                  onChangeEvents(r.events);
                  onNotify(`AI Co-Pilot proofread ${r.changed} caption cue(s).`, "ok");
                } catch (e: any) {
                  onNotify(e.message, "err");
                } finally {
                  setBusy(null);
                }
              }}
              className="flex items-center gap-1 rounded-lg border border-[#2EA8FF]/40 bg-[#2EA8FF]/10 px-2 py-1.5 text-[10px] font-semibold text-[#2EA8FF]"
            >
              <Sparkles className="h-3 w-3" /> AI Clean
            </button>
          )}
        </div>

        <button
          disabled={busy !== null || !events.length}
          onClick={buildAss}
          className="flex w-full items-center justify-center gap-1.5 rounded-lg bg-[#2EA8FF] py-2 text-xs font-bold text-black hover:bg-[#52B8FF] disabled:opacity-50"
        >
          <Wand2 className="h-3.5 w-3.5" /> {busy === "build" ? "Building..." : "Build .ASS + Glyph Proof"}
        </button>

        {/* Mandatory PIL Glyph Proof Preview */}
        {proofUrl && (
          <div className="space-y-1 rounded-lg border border-emerald-500/30 bg-emerald-950/20 p-2">
            <div className="flex items-center justify-between text-[10px] text-emerald-300">
              <span className="flex items-center gap-1 font-semibold">
                <CheckCircle2 className="h-3 w-3" /> PIL Glyph Proof
              </span>
              <a href={proofUrl} target="_blank" rel="noreferrer" className="text-[#2EA8FF] hover:underline">
                Full size ↗
              </a>
            </div>
            <img src={proofUrl} alt="FM Proof" className="w-full rounded border border-white/10" />
          </div>
        )}

        {/* Cue List */}
        <div className="space-y-1">
          {events.map((ev, idx) => (
            <button
              key={idx}
              onClick={() => {
                onSelectCaption(idx);
                onSeek(ev.start + 0.05);
              }}
              className="block w-full rounded-lg border border-white/[0.06] bg-[#0D0D0F] p-2 text-left transition hover:border-[#2EA8FF]/50"
            >
              <div className="flex items-center justify-between font-mono text-[9px] text-zinc-500">
                <span>
                  {ev.start.toFixed(2)}s → {ev.end.toFixed(2)}s
                </span>
                <span className="text-[#2EA8FF]">{ev.style}</span>
              </div>
              <div className="mt-0.5 line-clamp-2 text-[11px] text-zinc-200">{ev.text}</div>
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
