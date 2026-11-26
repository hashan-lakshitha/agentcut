import { useEffect, useMemo, useState } from "react";
import { Play, RotateCcw, Scissors, Sparkles } from "lucide-react";
import { api } from "../../../api";
import type { TranscriptDocument } from "../../../types";

interface Props {
  projectId: string;
  activeVideoRel: string;
  transcriptDoc: TranscriptDocument | null | undefined;
  initialDeletedIds?: number[];
  initialTrimPauses?: number | null;
  onSeek: (sec: number) => void;
  onRefresh: () => Promise<void>;
  onNotify: (msg: string, kind?: "ok" | "err") => void;
}

export function TextCutPanel({
  projectId,
  activeVideoRel,
  transcriptDoc,
  initialDeletedIds,
  initialTrimPauses,
  onSeek,
  onRefresh,
  onNotify,
}: Props) {
  const [deletedIds, setDeletedIds] = useState<Set<number>>(() => new Set(initialDeletedIds || []));
  const [trimPauses, setTrimPauses] = useState<string>(initialTrimPauses ? String(initialTrimPauses) : "0.65");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (initialDeletedIds) setDeletedIds(new Set(initialDeletedIds));
  }, [initialDeletedIds]);

  const words = transcriptDoc?.words || [];
  const pauseMap = useMemo(() => {
    const m = new Map<number, number>();
    (transcriptDoc?.pauses || []).forEach((p) => m.set(p.after_word_id, p.duration_s));
    return m;
  }, [transcriptDoc]);

  const toggleWord = (id: number) => {
    setDeletedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const runCut = async (renderNow: boolean) => {
    if (!words.length) return;
    setBusy(true);
    try {
      const pauseLimit = trimPauses.trim() ? Number(trimPauses) : null;
      const res = await api.runTextCut(projectId, {
        target_file: activeVideoRel || undefined,
        words,
        deleted_word_ids: Array.from(deletedIds),
        trim_pauses_over_s: pauseLimit && pauseLimit > 0 ? pauseLimit : null,
        alternate_punch_in: true,
        punch_in_scale: 1.13,
        render: renderNow,
        output_name: "textcut_edit.mp4",
      });
      onNotify(
        renderNow
          ? `Cutlist (${res.cut.segment_count} segs, -${res.cut.removed_duration_s}s) rendering now!`
          : `Saved cutlist (${res.cut.segment_count} segments · ${res.cut.kept_duration_s}s kept).`,
        "ok"
      );
      await onRefresh();
    } catch (e: any) {
      onNotify(e.message, "err");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="flex h-10 shrink-0 items-center justify-between border-b border-white/[0.06] px-3">
        <span className="text-xs font-semibold text-zinc-200">Cut by Text</span>
        {words.length > 0 && (
          <div className="flex items-center gap-1">
            <button
              onClick={() => {
                const retakes = transcriptDoc?.retake_word_ids || [];
                setDeletedIds((prev) => new Set([...prev, ...retakes]));
                onNotify(`Struck ${retakes.length} retake words.`, "ok");
              }}
              className="rounded px-1.5 py-0.5 text-[10px] text-amber-300 hover:bg-amber-500/10"
              title="Auto-strike repeated false starts"
            >
              <Sparkles className="inline h-3 w-3" /> Retakes
            </button>
            <button
              onClick={() => setDeletedIds(new Set())}
              className="rounded p-1 text-zinc-400 hover:text-white"
              title="Restore all words"
            >
              <RotateCcw className="h-3 w-3" />
            </button>
          </div>
        )}
      </div>

      {!words.length ? (
        <div className="flex flex-1 flex-col items-center justify-center gap-3 p-4 text-center">
          <Scissors className="h-6 w-6 text-[#2EA8FF]" />
          <p className="text-xs text-zinc-400">
            Transcribe with baked Moratuwa <strong className="text-zinc-200">SinhaSpeech</strong> to edit video by clicking words.
          </p>
          <button
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              try {
                await api.transcribe(projectId, {
                  target_file: activeVideoRel || undefined,
                  model: "sinhala_best",
                  language: "si",
                });
                onNotify("GPU SinhaSpeech transcription started.", "ok");
                await onRefresh();
              } catch (e: any) {
                onNotify(e.message, "err");
              } finally {
                setBusy(false);
              }
            }}
            className="rounded-lg bg-[#2EA8FF] px-3.5 py-1.5 text-xs font-bold text-black hover:bg-[#52B8FF]"
          >
            Run GPU Transcribe
          </button>
        </div>
      ) : (
        <div className="flex min-h-0 flex-1 flex-col gap-2.5 p-3">
          <div className="flex items-center justify-between rounded-lg border border-white/[0.07] bg-[#0D0D0F] px-2.5 py-1.5 text-[11px] text-zinc-400">
            <span>
              <strong className="text-emerald-300">{words.length - deletedIds.size}</strong> kept ·{" "}
              <strong className="text-rose-400">{deletedIds.size}</strong> cut
            </span>
            <label className="flex items-center gap-1">
              <span>Pause&gt;</span>
              <input
                type="number"
                step="0.1"
                value={trimPauses}
                onChange={(e) => setTrimPauses(e.target.value)}
                className="w-11 rounded border border-white/10 bg-[#141416] px-1 py-0.5 text-right font-mono text-[10px] text-white"
              />
              <span>s</span>
            </label>
          </div>

          <div className="flex-1 overflow-y-auto rounded-lg border border-white/[0.07] bg-[#0D0D0F] p-2.5 leading-7">
            <div className="flex flex-wrap items-center gap-x-1 gap-y-1">
              {words.map((w) => {
                const isDel = deletedIds.has(w.id);
                const pause = pauseMap.get(w.id);
                return (
                  <span key={w.id} className="inline-flex items-center gap-0.5">
                    <button
                      onClick={() => toggleWord(w.id)}
                      onDoubleClick={() => onSeek(w.start)}
                      title="Click: cut/keep · Double-click: seek"
                      className={`rounded px-1 py-0.5 text-xs transition ${
                        isDel
                          ? "bg-rose-500/20 text-rose-400/70 line-through"
                          : w.retake_candidate
                          ? "border border-amber-500/40 bg-amber-500/10 text-amber-200"
                          : "text-zinc-200 hover:bg-[#2EA8FF]/20"
                      }`}
                    >
                      {w.word}
                    </button>
                    {pause !== undefined && (
                      <button
                        onClick={() => onSeek(w.end)}
                        className="rounded bg-white/[0.06] px-1 font-mono text-[9px] text-zinc-500 hover:text-white"
                      >
                        {pause.toFixed(1)}s
                      </button>
                    )}
                  </span>
                );
              })}
            </div>
          </div>

          <div className="flex gap-1.5">
            <button
              disabled={busy}
              onClick={() => runCut(false)}
              className="flex-1 rounded-lg border border-white/10 bg-[#1B1B1E] py-1.5 text-[11px] font-semibold text-zinc-200 hover:bg-zinc-800"
            >
              Save Cutlist
            </button>
            <button
              disabled={busy}
              onClick={() => runCut(true)}
              className="flex flex-1 items-center justify-center gap-1 rounded-lg bg-[#2EA8FF] py-1.5 text-[11px] font-bold text-black hover:bg-[#52B8FF]"
            >
              <Play className="h-3 w-3 fill-current" /> Render Cut
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
