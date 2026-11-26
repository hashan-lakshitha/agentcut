import { useEffect, useMemo, useRef, useState } from "react";
import {
  Grid,
  Maximize2,
  MessageSquarePlus,
  Pause,
  Play,
  SkipBack,
  SkipForward,
  Subtitles,
  X,
} from "lucide-react";
import type {
  BrandKit,
  CaptionEvent,
  ColorGradeConfig,
  FrameNote,
  OverlayElementInfo,
  OverlayItem,
  ProjectFile,
} from "../../types";

interface Props {
  projectId: string;
  videoRef: React.RefObject<HTMLVideoElement | null>;
  iframeRef: React.RefObject<HTMLIFrameElement | null>;
  activeVideoFile: ProjectFile | null;
  width: number;
  height: number;
  fps: number;
  currentTime: number;
  durationS: number;
  playing: boolean;
  activeOverlay: OverlayItem | null;
  activeElements: OverlayElementInfo[];
  localTweaks: Record<string, Record<string, Record<string, any>>>;
  brandkit?: BrandKit;
  captions: CaptionEvent[];
  notes: FrameNote[];
  colorGrade: ColorGradeConfig;
  selectedElId: string | null;
  selectedCaptionIdx: number | null;
  noteMode: boolean;
  onTogglePlay: () => void;
  onSeek: (sec: number) => void;
  onTimeUpdate: (sec: number) => void;
  onLoadedDuration: (dur: number) => void;
  onPlayingChange: (isPlaying: boolean) => void;
  onIframeLoad: () => void;
  onSelectEl: (elId: string | null) => void;
  onSelectCaption: (idx: number | null) => void;
  onApplyElementTweak: (overlayId: string, elId: string, patch: Record<string, any>, commit: boolean) => void;
  onToggleNoteMode: (next?: boolean) => void;
  onCreateFrameNote: (timestampS: number, note: string, bbox: [number, number, number, number] | null) => Promise<void>;
}

function fmtSmpte(sec: number, fps = 30): string {
  const s = Math.max(0, sec);
  const hrs = Math.floor(s / 3600);
  const mins = Math.floor((s % 3600) / 60);
  const secs = Math.floor(s % 60);
  const frames = Math.floor((s - Math.floor(s)) * Math.max(1, Math.round(fps)));
  return [hrs, mins, secs, frames].map((n) => String(n).padStart(2, "0")).join(":");
}

export function PreviewCanvas({
  projectId,
  videoRef,
  iframeRef,
  activeVideoFile,
  width,
  height,
  fps,
  currentTime,
  durationS,
  playing,
  activeOverlay,
  activeElements,
  localTweaks,
  brandkit,
  captions,
  notes,
  colorGrade,
  selectedElId,
  selectedCaptionIdx,
  noteMode,
  onTogglePlay,
  onSeek,
  onTimeUpdate,
  onLoadedDuration,
  onPlayingChange,
  onIframeLoad,
  onSelectEl,
  onSelectCaption,
  onApplyElementTweak,
  onToggleNoteMode,
  onCreateFrameNote,
}: Props) {
  const stageBoxRef = useRef<HTMLDivElement | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [stageScale, setStageScale] = useState(1);
  const [fitScale, setFitScale] = useState<"fit" | "75" | "100">("fit");

  useEffect(() => {
    const el = stageBoxRef.current;
    if (!el) return;
    const update = () => {
      const w = el.clientWidth;
      if (w > 0 && width > 0) setStageScale(w / width);
    };
    update();
    const ro = new ResizeObserver(update);
    ro.observe(el);
    return () => ro.disconnect();
  }, [width, height]);
  const [showSafeZones, setShowSafeZones] = useState(true);
  const [showCaptions, setShowCaptions] = useState(true);
  const [snapGuide, setSnapGuide] = useState<{ x?: boolean; y?: boolean }>({});
  const [inlineEditElId, setInlineEditElId] = useState<string | null>(null);
  const [inlineEditVal, setInlineEditVal] = useState("");
  const [noteDragStart, setNoteDragStart] = useState<{ x: number; y: number } | null>(null);
  const [draftNoteBox, setDraftNoteBox] = useState<[number, number, number, number] | null>(null);
  const [noteText, setNoteText] = useState("");
  const [savingNote, setSavingNote] = useState(false);

  const activeCaptionIdx = useMemo(
    () => captions.findIndex((c) => currentTime >= c.start && currentTime <= c.end),
    [captions, currentTime]
  );
  const activeCaption = activeCaptionIdx >= 0 ? captions[activeCaptionIdx] : null;
  const isPortrait = height > width;

  const cssFilter = useMemo(() => {
    const br = 1 + (colorGrade.exposure || 0) * 1.4;
    const ct = colorGrade.contrast ?? 1;
    const sat = colorGrade.saturation ?? 1;
    const sepia = colorGrade.warmth > 0 ? colorGrade.warmth * 1.2 : 0;
    const hue = colorGrade.warmth < 0 ? colorGrade.warmth * 90 : 0;
    return `brightness(${br.toFixed(2)}) contrast(${ct.toFixed(2)}) saturate(${sat.toFixed(2)}) sepia(${sepia.toFixed(2)}) hue-rotate(${hue.toFixed(0)}deg)`;
  }, [colorGrade]);

  const startElementDrag = (e: React.MouseEvent, el: OverlayElementInfo, mode: "move" | "scale") => {
    if (!activeOverlay || noteMode) return;
    e.stopPropagation();
    e.preventDefault();
    onSelectEl(el.id);
    onSelectCaption(null);

    const stageRect = stageBoxRef.current?.getBoundingClientRect();
    if (!stageRect) return;

    const cur = localTweaks[activeOverlay.id]?.[el.id] || {};
    const origDx = Number(cur.dx || 0);
    const origDy = Number(cur.dy || 0);
    const origScale = Number(cur.scale ?? 1);
    const startX = e.clientX;
    const startY = e.clientY;
    const iframeW = (el as any).vw || stageRect.width;
    const iframeH = (el as any).vh || stageRect.height;
    const ratioX = iframeW / Math.max(1, stageRect.width);
    const ratioY = iframeH / Math.max(1, stageRect.height);

    let lastPatch: Record<string, any> = {};

    const onMove = (ev: MouseEvent) => {
      const mx = ev.clientX - startX;
      const my = ev.clientY - startY;
      if (mode === "move") {
        let dx = Math.round(origDx + mx * ratioX);
        let dy = Math.round(origDy + my * ratioY);
        const cx = el.rect.x + el.rect.w / 2 + mx / stageRect.width;
        const cy = el.rect.y + el.rect.h / 2 + my / stageRect.height;
        const snapX = Math.abs(cx - 0.5) < 0.012;
        const snapY = Math.abs(cy - 0.5) < 0.012;
        setSnapGuide({ x: snapX, y: snapY });
        if (snapX) dx = Math.round(origDx + (0.5 - (el.rect.x + el.rect.w / 2)) * iframeW);
        if (snapY) dy = Math.round(origDy + (0.5 - (el.rect.y + el.rect.h / 2)) * iframeH);
        lastPatch = { dx, dy };
      } else {
        const scale = Number(Math.max(0.35, Math.min(2.5, origScale + (mx + my) * 0.004)).toFixed(2));
        lastPatch = { scale };
      }
      onApplyElementTweak(activeOverlay.id, el.id, lastPatch, false);
    };

    const onUp = () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
      setSnapGuide({});
      if (Object.keys(lastPatch).length) {
        onApplyElementTweak(activeOverlay.id, el.id, lastPatch, true);
      }
    };

    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  };

  const handleSaveNote = async () => {
    if (!noteText.trim()) return;
    setSavingNote(true);
    try {
      await onCreateFrameNote(currentTime, noteText.trim(), draftNoteBox);
      setNoteText("");
      setDraftNoteBox(null);
      onToggleNoteMode(false);
    } finally {
      setSavingNote(false);
    }
  };

  const scaleClass = fitScale === "75" ? "scale-75" : fitScale === "100" ? "scale-100" : "";

  return (
    <section
      ref={containerRef}
      className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-xl border border-white/[0.08] bg-[#141416]"
    >
      {/* Pure Black Preview Stage Well */}
      <div className="relative flex min-h-0 flex-1 items-center justify-center overflow-hidden bg-[#0E0E10] p-3">
        <div
          ref={stageBoxRef}
          style={{
            aspectRatio: `${width || 16} / ${height || 9}`,
            height: isPortrait ? "100%" : undefined,
            width: isPortrait ? undefined : "100%",
          }}
          onClick={() => {
            if (!noteMode) {
              onSelectEl(null);
              setInlineEditElId(null);
            }
          }}
          onMouseDown={(e) => {
            if (!noteMode || !stageBoxRef.current) return;
            const r = stageBoxRef.current.getBoundingClientRect();
            const x = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
            const y = Math.max(0, Math.min(1, (e.clientY - r.top) / r.height));
            setNoteDragStart({ x, y });
            setDraftNoteBox([x, y, 0.01, 0.01]);
          }}
          onMouseMove={(e) => {
            if (!noteMode || !noteDragStart || !stageBoxRef.current) return;
            const r = stageBoxRef.current.getBoundingClientRect();
            const x2 = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width));
            const y2 = Math.max(0, Math.min(1, (e.clientY - r.top) / r.height));
            setDraftNoteBox([
              Math.min(noteDragStart.x, x2),
              Math.min(noteDragStart.y, y2),
              Math.max(0.01, Math.abs(x2 - noteDragStart.x)),
              Math.max(0.01, Math.abs(y2 - noteDragStart.y)),
            ]);
          }}
          onMouseUp={() => noteMode && setNoteDragStart(null)}
          className={`relative max-h-full max-w-full overflow-hidden rounded-md bg-black shadow-2xl transition-transform ${scaleClass} ${
            noteMode ? "cursor-crosshair ring-1 ring-amber-400/70" : ""
          }`}
        >
          {activeVideoFile ? (
            <video
              ref={videoRef}
              key={activeVideoFile.url}
              src={activeVideoFile.url}
              style={{ filter: cssFilter }}
              onPlay={() => onPlayingChange(true)}
              onPause={() => onPlayingChange(false)}
              onTimeUpdate={(e) => onTimeUpdate(e.currentTarget.currentTime)}
              onLoadedMetadata={(e) => {
                const dur = e.currentTarget.duration;
                if (Number.isFinite(dur)) {
                  onLoadedDuration(dur);
                  if (currentTime > 0.1 && currentTime < dur && e.currentTarget.currentTime < 0.1) {
                    e.currentTarget.currentTime = currentTime;
                  }
                }
              }}
              className="h-full w-full object-contain"
            />
          ) : (
            <div className="flex h-full w-full items-center justify-center bg-[#0A0E17] text-xs text-zinc-500">
              {!activeOverlay && <span>Motion Canvas Ready — select a 3D or Kinetic template</span>}
            </div>
          )}

          {/* Live Transparent HTML / 3D frame(t) Overlay Iframe — rendered at true native project resolution & scaled to fit stage! */}
          {activeOverlay && (
            <iframe
              ref={iframeRef}
              key={`${activeOverlay.id}_${brandkit?.fonts?.sinhala_fm || "fm"}_${brandkit?.fonts?.sinhala_font_mode || "fm"}`}
              sandbox="allow-scripts"
              src={`/api/projects/${projectId}/overlays/${activeOverlay.id}/preview`}
              title={activeOverlay.label}
              onLoad={onIframeLoad}
              style={{
                width: `${width || 1920}px`,
                height: `${height || 1080}px`,
                transform: `scale(${stageScale})`,
                transformOrigin: "top left",
              }}
              className="pointer-events-none absolute top-0 left-0 border-0 bg-transparent"
            />
          )}

          {/* Safe Zones Overlay */}
          {showSafeZones && (
            <div className="pointer-events-none absolute inset-0">
              {isPortrait ? (
                <div className="absolute inset-x-0 bottom-0 h-[15%] border-t border-dashed border-[#2EA8FF]/45 bg-[#2EA8FF]/5">
                  <span className="absolute right-2 top-1 text-[9px] font-medium text-[#2EA8FF]/80">9:16 Safe Zone</span>
                </div>
              ) : (
                <div className="absolute right-[2%] bottom-[4%] h-[28%] w-[20%] rounded border border-dashed border-amber-400/50 bg-amber-400/5">
                  <span className="absolute top-1 left-1.5 text-[9px] font-medium text-amber-300/80">PiP Safe Zone</span>
                </div>
              )}
            </div>
          )}

          {/* Smart Center Snap Lines */}
          {snapGuide.x && <div className="pointer-events-none absolute top-0 bottom-0 left-1/2 w-px bg-[#2EA8FF]" />}
          {snapGuide.y && <div className="pointer-events-none absolute right-0 left-0 top-1/2 h-px bg-[#2EA8FF]" />}

          {/* Live Caption Preview */}
          {showCaptions && activeCaption && (
            <div
              onClick={(e) => {
                e.stopPropagation();
                onSelectCaption(activeCaptionIdx);
                onSelectEl(null);
              }}
              style={{ bottom: isPortrait ? "16%" : "5%" }}
              className={`absolute left-1/2 max-w-[85%] -translate-x-1/2 cursor-pointer rounded-md px-3 py-1 text-center font-bold text-white shadow-lg transition ${
                selectedCaptionIdx === activeCaptionIdx
                  ? "bg-black/80 ring-2 ring-[#2EA8FF]"
                  : "bg-black/65 hover:ring-1 hover:ring-[#2EA8FF]/60"
              }`}
            >
              <div className="whitespace-pre-line text-sm leading-snug">{activeCaption.text}</div>
            </div>
          )}

          {/* Direct On-Canvas Drag / Scale / Double-Click Handles */}
          {!noteMode &&
            activeOverlay &&
            activeElements.map((el) => {
              if (el.rect.w <= 0.005 || el.rect.h <= 0.005) return null;
              const isSel = selectedElId === el.id;
              return (
                <div
                  key={el.id}
                  onMouseDown={(e) => startElementDrag(e, el, "move")}
                  onDoubleClick={(e) => {
                    e.stopPropagation();
                    if (el.editable_text) {
                      onSelectEl(el.id);
                      setInlineEditElId(el.id);
                      setInlineEditVal(localTweaks[activeOverlay.id]?.[el.id]?.text ?? el.text);
                    }
                  }}
                  style={{
                    left: `${el.rect.x * 100}%`,
                    top: `${el.rect.y * 100}%`,
                    width: `${el.rect.w * 100}%`,
                    height: `${el.rect.h * 100}%`,
                  }}
                  className={`absolute cursor-move transition-colors ${
                    isSel
                      ? "z-20 rounded border-2 border-[#2EA8FF] bg-[#2EA8FF]/10"
                      : "z-10 rounded border border-transparent hover:border-[#2EA8FF]/50 hover:bg-[#2EA8FF]/5"
                  }`}
                  title={`${el.label} — Drag to move${el.editable_text ? " · Double-click to edit" : ""}`}
                >
                  {isSel && (
                    <>
                      <span className="pointer-events-none absolute -top-5 left-0 whitespace-nowrap rounded bg-[#2EA8FF] px-1.5 py-0.5 text-[9px] font-bold text-black">
                        {el.label}
                      </span>
                      <div
                        onMouseDown={(e) => startElementDrag(e, el, "scale")}
                        className="absolute -right-1.5 -bottom-1.5 h-3 w-3 cursor-nwse-resize rounded-sm border border-black bg-[#2EA8FF]"
                        title="Drag corner to scale"
                      />
                    </>
                  )}
                  {inlineEditElId === el.id && (
                    <input
                      autoFocus
                      value={inlineEditVal}
                      onClick={(e) => e.stopPropagation()}
                      onMouseDown={(e) => e.stopPropagation()}
                      onChange={(e) => setInlineEditVal(e.target.value)}
                      onBlur={() => {
                        onApplyElementTweak(activeOverlay.id, el.id, { text: inlineEditVal }, true);
                        setInlineEditElId(null);
                      }}
                      onKeyDown={(e) => {
                        if (e.key === "Enter") {
                          onApplyElementTweak(activeOverlay.id, el.id, { text: inlineEditVal }, true);
                          setInlineEditElId(null);
                        } else if (e.key === "Escape") {
                          setInlineEditElId(null);
                        }
                      }}
                      className="absolute inset-0 z-30 w-full rounded border-2 border-[#2EA8FF] bg-black/95 px-2 text-xs font-semibold text-white outline-none"
                    />
                  )}
                </div>
              );
            })}

          {/* Open Frame Notes Near Playhead */}
          {notes
            .filter((n) => n.status === "open" && n.bbox && Math.abs(n.timestamp_s - currentTime) <= 0.5)
            .map((n) => (
              <div
                key={n.id}
                style={{
                  left: `${n.bbox![0] * 100}%`,
                  top: `${n.bbox![1] * 100}%`,
                  width: `${n.bbox![2] * 100}%`,
                  height: `${n.bbox![3] * 100}%`,
                }}
                className="pointer-events-none absolute z-20 rounded border-2 border-amber-400 bg-amber-400/10"
              >
                <span className="absolute -top-5 left-0 whitespace-nowrap rounded bg-amber-400 px-1.5 py-0.5 text-[9px] font-bold text-black">
                  {n.note.slice(0, 26)}
                </span>
              </div>
            ))}

          {/* Active Draft Note Box */}
          {noteMode && draftNoteBox && (
            <div
              style={{
                left: `${draftNoteBox[0] * 100}%`,
                top: `${draftNoteBox[1] * 100}%`,
                width: `${draftNoteBox[2] * 100}%`,
                height: `${draftNoteBox[3] * 100}%`,
              }}
              className="pointer-events-none absolute z-30 rounded border-2 border-amber-400 bg-amber-400/15"
            />
          )}
        </div>
      </div>

      {/* Inline AI Note Composer Strip */}
      {noteMode && (
        <div className="flex items-center gap-2 border-t border-amber-500/35 bg-amber-950/30 px-3 py-1.5">
          <span className="shrink-0 font-mono text-[10px] font-semibold text-amber-300">
            @{fmtSmpte(currentTime, fps)}
          </span>
          <input
            value={noteText}
            onChange={(e) => setNoteText(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && handleSaveNote()}
            placeholder="Box an area on canvas & write fix note for Antigravity MCP..."
            className="flex-1 rounded-md border border-amber-500/35 bg-[#0A0A0B] px-2.5 py-1 text-xs text-white outline-none"
          />
          <button
            disabled={savingNote || !noteText.trim()}
            onClick={handleSaveNote}
            className="rounded-md bg-amber-400 px-2.5 py-1 text-[11px] font-bold text-black hover:bg-amber-300 disabled:opacity-50"
          >
            {savingNote ? "Saving..." : "Pin Note"}
          </button>
          <button onClick={() => onToggleNoteMode(false)} className="text-zinc-400 hover:text-white">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* OpenCut-Style Bottom Transport Strip */}
      <div className="flex h-10 shrink-0 items-center justify-between border-t border-white/[0.06] bg-[#141416] px-3 select-none">
        {/* Left: Blue/Gray SMPTE Timecode */}
        <div className="flex items-center gap-1.5 font-mono text-[11px]">
          <span className="font-semibold text-[#2EA8FF]">{fmtSmpte(currentTime, fps)}</span>
          <span className="text-zinc-600">/</span>
          <span className="text-zinc-400">{fmtSmpte(durationS, fps)}</span>
        </div>

        {/* Center: Minimal Transport Controls */}
        <div className="flex items-center gap-1">
          <button
            onClick={() => onSeek(currentTime - 1)}
            className="rounded p-1.5 text-zinc-400 transition hover:bg-white/[0.06] hover:text-white"
            title="Back 1s"
          >
            <SkipBack className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={onTogglePlay}
            className="flex h-7 w-7 items-center justify-center rounded-full text-white transition hover:bg-white/10"
            title="Play / Pause (Space)"
          >
            {playing ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4 fill-current" />}
          </button>
          <button
            onClick={() => onSeek(currentTime + 1)}
            className="rounded p-1.5 text-zinc-400 transition hover:bg-white/[0.06] hover:text-white"
            title="Forward 1s"
          >
            <SkipForward className="h-3.5 w-3.5" />
          </button>
        </div>

        {/* Right: Note · CC · Safe Zone · Fit Dropdown · Fullscreen */}
        <div className="flex items-center gap-1.5">
          <button
            onClick={() => onToggleNoteMode()}
            className={`rounded p-1.5 transition ${
              noteMode ? "bg-amber-400 text-black" : "text-zinc-400 hover:bg-white/[0.06] hover:text-white"
            }`}
            title="Pin visual frame note (N)"
          >
            <MessageSquarePlus className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={() => setShowCaptions((v) => !v)}
            className={`rounded p-1.5 transition ${
              showCaptions ? "text-[#2EA8FF]" : "text-zinc-500 hover:text-zinc-200"
            }`}
            title="Toggle live subtitles preview"
          >
            <Subtitles className="h-3.5 w-3.5" />
          </button>
          <button
            onClick={() => setShowSafeZones((v) => !v)}
            className={`rounded p-1.5 transition ${
              showSafeZones ? "text-[#2EA8FF]" : "text-zinc-500 hover:text-zinc-200"
            }`}
            title="Toggle Broadcast PiP / 9:16 Safe Zones"
          >
            <Grid className="h-3.5 w-3.5" />
          </button>
          <select
            value={fitScale}
            onChange={(e) => setFitScale(e.target.value as any)}
            className="rounded-md border border-white/10 bg-[#1B1B1E] px-2 py-0.5 text-[11px] text-zinc-200 outline-none"
          >
            <option value="fit">Fit</option>
            <option value="75">75%</option>
            <option value="100">100%</option>
          </select>
          <button
            onClick={() => containerRef.current?.requestFullscreen?.().catch(() => {})}
            className="rounded p-1.5 text-zinc-400 transition hover:bg-white/[0.06] hover:text-white"
            title="Fullscreen preview"
          >
            <Maximize2 className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>
    </section>
  );
}
