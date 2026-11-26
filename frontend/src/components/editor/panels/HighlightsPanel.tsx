import { useState } from "react";
import { Flame, Play, Scissors, Sparkles } from "lucide-react";
import { api } from "../../../api";
import type { HighlightCandidate } from "../../../types";

interface Props {
  projectId: string;
  activeVideoRel: string;
  highlights: { candidates?: HighlightCandidate[] } | null;
  onSeek: (sec: number) => void;
  onRefresh: () => Promise<void>;
  onNotify: (msg: string, kind?: "ok" | "err") => void;
}

export function HighlightsPanel({ projectId, activeVideoRel, highlights, onSeek, onRefresh, onNotify }: Props) {
  const [model, setModel] = useState("sinhala_best");
  const [windowS, setWindowS] = useState(60);
  const [autoVertical, setAutoVertical] = useState(false);
  const [selected, setSelected] = useState<Record<number, boolean>>({});
  const [busy, setBusy] = useState<string | null>(null);

  const cands = highlights?.candidates || [];

  const isChecked = (rank: number, idx: number) => (rank in selected ? selected[rank] : idx < 3);

  const scan = async () => {
    setBusy("scan");
    try {
      await api.findHighlights(projectId, {
        target_file: activeVideoRel || undefined,
        language: model.startsWith("tamil") ? "ta" : "si",
        model,
        window_s: windowS,
        top_k: 8,
      });
      onNotify("GPU Highlight Scanner started (SinhaSpeech + audio peaks + scene cuts).", "ok");
      await onRefresh();
    } catch (e: any) {
      onNotify(e.message, "err");
    } finally {
      setBusy(null);
    }
  };

  const extractSelected = async () => {
    const clips = cands
      .filter((c, i) => isChecked(c.rank, i))
      .map((c) => ({ name: `clip_${String(c.rank).padStart(2, "0")}`, start: c.start, end: c.end }));
    if (!clips.length) return;
    setBusy("extract");
    try {
      await api.extractClips(projectId, {
        target_file: activeVideoRel || undefined,
        clips,
        accurate_trim: true,
        auto_polish_vertical: autoVertical,
        ignore_corner_pip: true,
      });
      onNotify(`Extracting ${clips.length} viral clip(s) in background.`, "ok");
      await onRefresh();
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
          <Flame className="h-3.5 w-3.5 text-amber-400" /> AI Highlights
        </span>
        {cands.length > 0 && (
          <button
            disabled={busy !== null}
            onClick={async () => {
              setBusy("ai");
              try {
                const r = await api.aiPickHighlights(cands, 4);
                const next: Record<number, boolean> = {};
                cands.forEach((c) => (next[c.rank] = false));
                r.picks.forEach((p) => (next[p.rank] = true));
                setSelected(next);
                onNotify(`AI Co-Pilot selected ${r.picks.length} strongest viral moments.`, "ok");
              } catch (e: any) {
                onNotify(e.message, "err");
              } finally {
                setBusy(null);
              }
            }}
            className="flex items-center gap-1 rounded px-1.5 py-0.5 text-[10px] text-[#2EA8FF] hover:bg-[#2EA8FF]/10"
          >
            <Sparkles className="h-3 w-3" /> AI Pick
          </button>
        )}
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto p-3 text-xs">
        <div className="space-y-2 rounded-xl border border-white/[0.07] bg-[#0D0D0F] p-2.5">
          <div className="grid grid-cols-2 gap-2">
            <select
              value={model}
              onChange={(e) => setModel(e.target.value)}
              className="rounded-md border border-white/10 bg-[#141416] px-2 py-1 text-[11px] text-white"
            >
              <option value="sinhala_best">SinhaSpeech (SI)</option>
              <option value="tamil_best">Tamil Turbo</option>
              <option value="turbo">Whisper Turbo</option>
            </select>
            <input
              type="number"
              min="15"
              max="180"
              value={windowS}
              onChange={(e) => setWindowS(Number(e.target.value))}
              className="rounded-md border border-white/10 bg-[#141416] px-2 py-1 text-[11px] text-white"
              title="Highlight window seconds"
            />
          </div>
          <button
            disabled={busy !== null}
            onClick={scan}
            className="w-full rounded-lg bg-[#2EA8FF] py-1.5 text-xs font-bold text-black hover:bg-[#52B8FF] disabled:opacity-50"
          >
            {busy === "scan" ? "Scanning..." : "Scan Video for Viral Clips"}
          </button>
        </div>

        {cands.length > 0 && (
          <>
            <div className="space-y-1.5">
              {cands.map((c, idx) => (
                <div
                  key={c.rank}
                  className="rounded-lg border border-white/[0.07] bg-[#0D0D0F] p-2.5 transition hover:border-white/15"
                >
                  <div className="flex items-center justify-between gap-2">
                    <label className="flex items-center gap-2 font-semibold text-zinc-100">
                      <input
                        type="checkbox"
                        checked={isChecked(c.rank, idx)}
                        onChange={(e) => setSelected((prev) => ({ ...prev, [c.rank]: e.target.checked }))}
                      />
                      <span>#{c.rank}</span>
                      <span className="font-mono text-[10px] text-[#2EA8FF]">{c.time_range}</span>
                    </label>
                    <div className="flex items-center gap-1.5">
                      <span className="rounded bg-amber-500/15 px-1.5 py-0.5 font-mono text-[10px] text-amber-300">
                        {Math.round(c.score)}
                      </span>
                      <button
                        onClick={() => onSeek(c.start)}
                        className="rounded bg-white/10 p-1 text-zinc-200 hover:bg-[#2EA8FF] hover:text-black"
                        title="Preview moment"
                      >
                        <Play className="h-3 w-3 fill-current" />
                      </button>
                    </div>
                  </div>
                  <p className="mt-1 line-clamp-2 text-[11px] text-zinc-400">{c.excerpt}</p>
                </div>
              ))}
            </div>

            <div className="space-y-2 border-t border-white/[0.06] pt-2">
              <label className="flex items-center gap-2 text-[11px] text-zinc-300">
                <input
                  type="checkbox"
                  checked={autoVertical}
                  onChange={(e) => setAutoVertical(e.target.checked)}
                />
                Auto-polish 9:16 vertical (YuNet PiP-safe)
              </label>
              <button
                disabled={busy !== null}
                onClick={extractSelected}
                className="flex w-full items-center justify-center gap-1.5 rounded-lg bg-emerald-600 py-2 text-xs font-semibold text-white hover:bg-emerald-500"
              >
                <Scissors className="h-3.5 w-3.5" /> Extract Selected Clips
              </button>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
