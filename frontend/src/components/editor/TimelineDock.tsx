import { useRef, useState } from "react";
import {
  Eye,
  EyeOff,
  Film,
  Layers,
  Lock,
  Magnet,
  MessageSquarePlus,
  Scissors,
  Trash2,
  Undo2,
  Volume2,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import type { CaptionEvent, FrameNote, OverlayItem, TranscriptDocument } from "../../types";

interface Props {
  projectName: string;
  activeVideoName: string;
  durationS: number;
  fps: number;
  currentTime: number;
  overlays: OverlayItem[];
  captions: CaptionEvent[];
  notes: FrameNote[];
  transcriptDoc?: TranscriptDocument | null;
  deletedWordIds?: number[];
  selectedOverlayId: string | null;
  selectedCaptionIdx: number | null;
  canUndo: boolean;
  onSeek: (sec: number) => void;
  onUndo: () => void;
  onSelectOverlay: (id: string | null) => void;
  onSelectCaption: (idx: number | null) => void;
  onUpdateOverlayTiming: (overlayId: string, startS: number, durationS: number, commit: boolean) => void;
  onDeleteSelectedOverlay: () => void;
  onPinNote: () => void;
  onOpenTextCut: () => void;
}

type DragKind = "move" | "resize-l" | "resize-r";

function fmtRulerSec(sec: number): string {
  const m = Math.floor(sec / 60);
  const s = Math.floor(sec % 60);
  return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
}

export function TimelineDock({
  activeVideoName,
  durationS,
  fps,
  currentTime,
  overlays,
  captions,
  notes,
  transcriptDoc,
  deletedWordIds,
  selectedOverlayId,
  selectedCaptionIdx,
  canUndo,
  onSeek,
  onUndo,
  onSelectOverlay,
  onSelectCaption,
  onUpdateOverlayTiming,
  onDeleteSelectedOverlay,
  onPinNote,
  onOpenTextCut,
}: Props) {
  const [zoom, setZoom] = useState(1.5);
  const [snapEnabled, setSnapEnabled] = useState(true);
  const [hideOverlaysTrack, setHideOverlaysTrack] = useState(false);
  const [hideCaptionsTrack, setHideCaptionsTrack] = useState(false);

  const laneAreaRef = useRef<HTMLDivElement | null>(null);
  const totalDur = Math.max(1, durationS || 10);
  const deletedSet = new Set(deletedWordIds || []);

  const clientXToTime = (clientX: number) => {
    const el = laneAreaRef.current;
    if (!el) return 0;
    const r = el.getBoundingClientRect();
    const frac = Math.max(0, Math.min(1, (clientX - r.left) / Math.max(1, r.width)));
    return frac * totalDur;
  };

  // Drag playhead smoothly across ruler
  const startScrub = (e: React.MouseEvent) => {
    onSeek(clientXToTime(e.clientX));
    const onMove = (ev: MouseEvent) => onSeek(clientXToTime(ev.clientX));
    const onUp = () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  // Drag / edge-trim overlay clip on timeline
  const startClipDrag = (e: React.MouseEvent, ov: OverlayItem, kind: DragKind) => {
    e.stopPropagation();
    onSelectOverlay(ov.id);
    onSelectCaption(null);

    const startClientX = e.clientX;
    const origStart = ov.start_s;
    const origDur = ov.duration_s;

    const compute = (clientX: number) => {
      const el = laneAreaRef.current;
      if (!el) return { s: origStart, d: origDur };
      const dt = ((clientX - startClientX) / Math.max(1, el.getBoundingClientRect().width)) * totalDur;
      let s = origStart;
      let d = origDur;
      if (kind === "move") {
        s = Math.max(0, Math.min(totalDur - 0.2, origStart + dt));
        if (snapEnabled && Math.abs(s - currentTime) < 0.25) s = currentTime;
      } else if (kind === "resize-l") {
        const clamped = Math.max(-origStart, Math.min(origDur - 0.3, dt));
        s = origStart + clamped;
        d = origDur - clamped;
      } else {
        d = Math.max(0.3, Math.min(totalDur - origStart, origDur + dt));
      }
      return { s: Number(s.toFixed(2)), d: Number(d.toFixed(2)) };
    };

    const onMove = (ev: MouseEvent) => {
      const { s, d } = compute(ev.clientX);
      onUpdateOverlayTiming(ov.id, s, d, false);
    };
    const onUp = (ev: MouseEvent) => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
      const { s, d } = compute(ev.clientX);
      onUpdateOverlayTiming(ov.id, s, d, true);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  // Frame-accurate ruler ticks (like OpenCut: 00:00 · 10f · 20f · 00:01)
  const majorStepS = totalDur / Math.max(4, Math.min(18, Math.round(6 * zoom)));
  const niceStep = majorStepS >= 10 ? Math.round(majorStepS / 5) * 5 : majorStepS >= 2 ? Math.round(majorStepS) : 1;
  const majors: number[] = [];
  for (let t = 0; t <= totalDur + 0.001; t += Math.max(1, niceStep)) {
    majors.push(t);
  }
  const playheadPct = Math.min(100, Math.max(0, (currentTime / totalDur) * 100));

  return (
    <section className="flex h-full min-h-0 flex-col overflow-hidden rounded-xl border border-white/[0.08] bg-[#141416] select-none">
      {/* OpenCut-Style Timeline Toolbar */}
      <div className="flex h-9 shrink-0 items-center justify-between border-b border-white/[0.06] px-2.5">
        {/* Left Action Icons */}
        <div className="flex items-center gap-1">
          <button
            onClick={onOpenTextCut}
            className="rounded-md p-1.5 text-zinc-400 transition hover:bg-white/[0.06] hover:text-white"
            title="Transcript Cut-by-Text (Split & Trim)"
          >
            <Scissors className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={onUndo}
            disabled={!canUndo}
            className="rounded-md p-1.5 text-zinc-400 transition hover:bg-white/[0.06] hover:text-white disabled:opacity-30"
            title="Undo hand tweak (Ctrl+Z)"
          >
            <Undo2 className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={onPinNote}
            className="rounded-md p-1.5 text-zinc-400 transition hover:bg-white/[0.06] hover:text-amber-300"
            title="Pin AI Frame Note at playhead (N)"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" />
          </button>
          <button
            disabled={!selectedOverlayId}
            onClick={onDeleteSelectedOverlay}
            className="rounded-md p-1.5 text-zinc-400 transition hover:bg-white/[0.06] hover:text-rose-400 disabled:opacity-30"
            title="Delete selected overlay"
          >
            <Trash2 className="h-3.5 w-3.5" />
          </button>
        </div>

        {/* Center Scene Pill */}
        <div className="flex items-center gap-1.5 rounded-md border border-white/[0.08] bg-[#1B1B1E] px-2.5 py-0.5 text-[11px] font-medium text-zinc-200">
          <span>Main scene</span>
          <Layers className="h-3 w-3 text-zinc-400" />
        </div>

        {/* Right: Snap Magnet + Smooth Sky-Blue Zoom Slider */}
        <div className="flex items-center gap-2">
          <button
            onClick={() => setSnapEnabled((s) => !s)}
            className={`rounded-md p-1 transition ${
              snapEnabled ? "bg-[#2EA8FF]/15 text-[#2EA8FF]" : "text-zinc-500 hover:text-zinc-200"
            }`}
            title="Toggle playhead snapping"
          >
            <Magnet className="h-3.5 w-3.5" />
          </button>
          <div className="flex items-center gap-1.5">
            <button
              onClick={() => setZoom((z) => Math.max(1, Number((z - 0.5).toFixed(1))))}
              className="text-zinc-400 hover:text-white"
            >
              <ZoomOut className="h-3.5 w-3.5" />
            </button>
            <input
              type="range"
              min="1"
              max="6"
              step="0.25"
              value={zoom}
              onChange={(e) => setZoom(Number(e.target.value))}
              className="h-1 w-20 cursor-pointer"
              title={`Timeline zoom ${zoom}x`}
            />
            <button
              onClick={() => setZoom((z) => Math.min(6, Number((z + 0.5).toFixed(1))))}
              className="text-zinc-400 hover:text-white"
            >
              <ZoomIn className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Track Controls Column + Scrollable Multi-Track Canvas */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        {/* Left Track Header Icons (Mute / Eye / Lock — OpenCut style) */}
        <div className="flex w-[78px] shrink-0 flex-col border-r border-white/[0.07] bg-[#111113] text-zinc-500">
          <div className="h-7 shrink-0 border-b border-white/[0.06]" />
          <div className="flex h-10 shrink-0 items-center justify-between border-b border-white/[0.05] px-2">
            <span className="text-[9px] font-semibold uppercase tracking-wider text-zinc-400">OV</span>
            <button
              onClick={() => setHideOverlaysTrack((v) => !v)}
              className="hover:text-white"
              title="Toggle Overlays visibility"
            >
              {hideOverlaysTrack ? <EyeOff className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
            </button>
          </div>
          <div className="flex h-9 shrink-0 items-center justify-between border-b border-white/[0.05] px-2">
            <span className="text-[9px] font-semibold uppercase tracking-wider text-zinc-400">CC</span>
            <button
              onClick={() => setHideCaptionsTrack((v) => !v)}
              className="hover:text-white"
              title="Toggle Captions track"
            >
              {hideCaptionsTrack ? <EyeOff className="h-3 w-3" /> : <Eye className="h-3 w-3" />}
            </button>
          </div>
          <div className="flex h-11 shrink-0 items-center justify-between border-b border-white/[0.05] px-2">
            <span className="text-[9px] font-semibold uppercase tracking-wider text-zinc-300">V1</span>
            <div className="flex items-center gap-1">
              <Volume2 className="h-3 w-3" />
              <Lock className="h-2.5 w-2.5 opacity-50" />
            </div>
          </div>
          <div className="flex h-8 shrink-0 items-center justify-between px-2">
            <span className="text-[9px] font-semibold uppercase tracking-wider text-amber-400/80">AI</span>
            <span className="font-mono text-[9px]">{notes.length}</span>
          </div>
        </div>

        {/* Scrollable Ruler + Track Lanes */}
        <div className="flex-1 overflow-x-auto overflow-y-auto bg-[#121214]">
          <div
            ref={laneAreaRef}
            style={{ width: `${zoom * 100}%`, minWidth: "100%" }}
            className="relative min-h-full"
          >
            {/* SMPTE Frame-Ticked Ruler */}
            <div
              onMouseDown={startScrub}
              className="relative h-7 cursor-ew-resize border-b border-white/[0.06] bg-[#141416]"
            >
              {majors.map((t) => {
                const pct = (t / totalDur) * 100;
                const sub1 = ((t + niceStep / 3) / totalDur) * 100;
                const sub2 = ((t + (niceStep * 2) / 3) / totalDur) * 100;
                return (
                  <div key={t}>
                    <div
                      style={{ left: `${pct}%` }}
                      className="pointer-events-none absolute top-0 bottom-0 border-l border-white/15 pl-1 pt-1 font-mono text-[9px] text-zinc-500"
                    >
                      {fmtRulerSec(t)}
                    </div>
                    {niceStep === 1 && sub1 < 99 && (
                      <div
                        style={{ left: `${sub1}%` }}
                        className="pointer-events-none absolute bottom-0 h-2.5 border-l border-white/10 pl-0.5 font-mono text-[8px] text-zinc-600"
                      >
                        {Math.round(fps / 3)}f
                      </div>
                    )}
                    {niceStep === 1 && sub2 < 99 && (
                      <div
                        style={{ left: `${sub2}%` }}
                        className="pointer-events-none absolute bottom-0 h-2.5 border-l border-white/10 pl-0.5 font-mono text-[8px] text-zinc-600"
                      >
                        {Math.round((fps * 2) / 3)}f
                      </div>
                    )}
                  </div>
                );
              })}
            </div>

            {/* Track 1: HTML Motion Overlays (Draggable & Edge-Resizable) */}
            <div
              onClick={(e) => onSeek(clientXToTime(e.clientX))}
              className="relative h-10 border-b border-dashed border-white/[0.06]"
            >
              {!hideOverlaysTrack &&
                overlays.map((ov) => {
                  const leftPct = Math.min(99, (ov.start_s / totalDur) * 100);
                  const widthPct = Math.max(2, Math.min(100 - leftPct, (ov.duration_s / totalDur) * 100));
                  const sel = selectedOverlayId === ov.id;
                  return (
                    <div
                      key={ov.id}
                      onMouseDown={(e) => startClipDrag(e, ov, "move")}
                      onClick={(e) => {
                        e.stopPropagation();
                        onSelectOverlay(ov.id);
                        onSelectCaption(null);
                      }}
                      style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                      className={`absolute top-1.5 bottom-1.5 flex items-center overflow-hidden rounded-md border px-2 text-[10px] font-medium transition-colors ${
                        sel
                          ? "border-[#2EA8FF] bg-[#2EA8FF]/25 text-white shadow"
                          : "border-indigo-400/35 bg-indigo-500/20 text-indigo-100 hover:bg-indigo-500/30"
                      } cursor-grab active:cursor-grabbing`}
                      title={`${ov.label} (${ov.start_s}s → ${ov.end_s}s)`}
                    >
                      <div
                        onMouseDown={(e) => startClipDrag(e, ov, "resize-l")}
                        className="absolute top-0 bottom-0 left-0 w-2 cursor-ew-resize hover:bg-[#2EA8FF]/60"
                      />
                      <span className="truncate">{ov.label}</span>
                      <div
                        onMouseDown={(e) => startClipDrag(e, ov, "resize-r")}
                        className="absolute top-0 right-0 bottom-0 w-2 cursor-ew-resize hover:bg-[#2EA8FF]/60"
                      />
                    </div>
                  );
                })}
            </div>

            {/* Track 2: Subtitles / Captions */}
            <div
              onClick={(e) => onSeek(clientXToTime(e.clientX))}
              className="relative h-9 border-b border-dashed border-white/[0.06]"
            >
              {!hideCaptionsTrack &&
                captions.map((c, idx) => {
                  const leftPct = Math.min(99, (c.start / totalDur) * 100);
                  const widthPct = Math.max(1.2, Math.min(100 - leftPct, ((c.end - c.start) / totalDur) * 100));
                  const sel = selectedCaptionIdx === idx;
                  return (
                    <button
                      key={idx}
                      onClick={(e) => {
                        e.stopPropagation();
                        onSelectCaption(idx);
                        onSelectOverlay(null);
                        onSeek(c.start + 0.05);
                      }}
                      style={{ left: `${leftPct}%`, width: `${widthPct}%` }}
                      className={`absolute top-1.5 bottom-1.5 truncate rounded border px-1.5 text-left text-[9px] ${
                        sel
                          ? "border-[#2EA8FF] bg-emerald-500/35 text-white"
                          : "border-emerald-500/30 bg-emerald-500/15 text-emerald-100 hover:bg-emerald-500/25"
                      }`}
                      title={`${c.start}s - ${c.end}s: ${c.text}`}
                    >
                      {c.text}
                    </button>
                  );
                })}
            </div>

            {/* Track 3: Main Video V1 + Cut-by-Text Deleted Masks */}
            <div
              onClick={(e) => onSeek(clientXToTime(e.clientX))}
              className="relative h-11 border-b border-dashed border-white/[0.06]"
            >
              <div className="absolute inset-x-0 top-1.5 bottom-1.5 flex items-center gap-1.5 overflow-hidden rounded-md border border-white/10 bg-[#1B1D24] px-2.5 text-[11px] font-medium text-zinc-200">
                <Film className="h-3.5 w-3.5 shrink-0 text-[#2EA8FF]" />
                <span className="truncate">{activeVideoName || "source.mp4"}</span>
              </div>
              {(transcriptDoc?.words || [])
                .filter((w) => deletedSet.has(w.id))
                .map((w) => (
                  <div
                    key={w.id}
                    style={{
                      left: `${(w.start / totalDur) * 100}%`,
                      width: `${Math.max(0.4, ((w.end - w.start) / totalDur) * 100)}%`,
                    }}
                    className="pointer-events-none absolute top-1.5 bottom-1.5 bg-rose-500/50"
                    title={`Cut: "${w.word}"`}
                  />
                ))}
            </div>

            {/* Track 4: AI Frame Note Markers */}
            <div onClick={(e) => onSeek(clientXToTime(e.clientX))} className="relative h-8">
              {notes.map((n) => {
                const pct = Math.min(99.2, Math.max(0.8, (n.timestamp_s / totalDur) * 100));
                return (
                  <button
                    key={n.id}
                    onClick={(e) => {
                      e.stopPropagation();
                      onSeek(n.timestamp_s);
                    }}
                    style={{ left: `${pct}%` }}
                    className={`absolute top-2 h-3.5 w-3.5 -translate-x-1/2 rotate-45 rounded-[2px] border border-black transition hover:scale-125 ${
                      n.status === "open" ? "bg-amber-400" : "bg-emerald-400"
                    }`}
                    title={`@${n.timestamp_s.toFixed(2)}s (${n.status}): ${n.note}`}
                  />
                );
              })}
            </div>

            {/* Full-Height Draggable Sky-Blue Playhead (Exact OpenCut Signature) */}
            <div
              style={{ left: `${playheadPct}%` }}
              onMouseDown={startScrub}
              className="absolute top-0 bottom-0 z-30 w-0.5 cursor-ew-resize bg-[#2EA8FF] shadow-[0_0_8px_rgba(46,168,255,0.65)]"
            >
              <div className="absolute -top-0.5 -left-1.5 h-3 w-3.5 rounded-b-sm bg-[#2EA8FF]" />
            </div>
          </div>
        </div>
      </div>
    </section>
  );
}
