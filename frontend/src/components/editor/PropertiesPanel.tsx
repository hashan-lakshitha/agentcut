import { Eye, RotateCcw, Sliders, Subtitles, Trash2, Wand2 } from "lucide-react";
import type { CaptionEvent, OverlayElementInfo, OverlayItem } from "../../types";

interface Props {
  activeOverlay: OverlayItem | null;
  activeElements: OverlayElementInfo[];
  selectedElId: string | null;
  localTweaks: Record<string, Record<string, Record<string, any>>>;
  captions: CaptionEvent[];
  selectedCaptionIdx: number | null;
  busy: string | null;
  onSelectEl: (id: string | null) => void;
  onApplyElementTweak: (overlayId: string, elId: string, patch: Record<string, any>, commit: boolean) => void;
  onProofOverlay: (overlay: OverlayItem) => void;
  onBakeOverlay: (overlay: OverlayItem) => void;
  onDeleteOverlay: (overlayId: string) => void;
  onChangeCaptions: (next: CaptionEvent[]) => void;
}

export function PropertiesPanel({
  activeOverlay,
  activeElements,
  selectedElId,
  localTweaks,
  captions,
  selectedCaptionIdx,
  busy,
  onSelectEl,
  onApplyElementTweak,
  onProofOverlay,
  onBakeOverlay,
  onDeleteOverlay,
  onChangeCaptions,
}: Props) {
  const selectedEl = activeElements.find((e) => e.id === selectedElId) || null;
  const curTweak = activeOverlay && selectedEl ? localTweaks[activeOverlay.id]?.[selectedEl.id] || {} : {};
  const selectedCaption = selectedCaptionIdx !== null ? captions[selectedCaptionIdx] : null;

  // 1. Caption Cue Selected
  if (selectedCaption && selectedCaptionIdx !== null) {
    return (
      <aside className="flex h-full w-full flex-col overflow-hidden rounded-xl border border-white/[0.08] bg-[#141416]">
        <div className="flex h-10 shrink-0 items-center justify-between border-b border-white/[0.06] px-3.5">
          <span className="flex items-center gap-1.5 text-xs font-semibold text-zinc-200">
            <Subtitles className="h-3.5 w-3.5 text-[#2EA8FF]" /> Caption #{selectedCaptionIdx + 1}
          </span>
          <span className="rounded bg-white/[0.06] px-1.5 py-0.5 text-[10px] text-zinc-400">
            {selectedCaption.style}
          </span>
        </div>

        <div className="flex-1 space-y-3.5 overflow-y-auto p-3.5 text-xs">
          <label className="block space-y-1.5 text-zinc-400">
            <span>Text (Sinhala / Tamil / EN)</span>
            <textarea
              rows={3}
              value={selectedCaption.text}
              onChange={(e) =>
                onChangeCaptions(
                  captions.map((c, i) => (i === selectedCaptionIdx ? { ...c, text: e.target.value } : c))
                )
              }
              className="w-full rounded-lg border border-white/10 bg-[#0D0D0F] p-2.5 text-xs text-white outline-none focus:border-[#2EA8FF]"
            />
          </label>

          <div className="grid grid-cols-2 gap-2.5">
            <label className="space-y-1 text-[11px] text-zinc-400">
              <span>Start (s)</span>
              <input
                type="number"
                step="0.05"
                value={selectedCaption.start}
                onChange={(e) =>
                  onChangeCaptions(
                    captions.map((c, i) =>
                      i === selectedCaptionIdx ? { ...c, start: Number(e.target.value) } : c
                    )
                  )
                }
                className="w-full rounded-lg border border-white/10 bg-[#0D0D0F] px-2.5 py-1.5 font-mono text-xs text-white outline-none"
              />
            </label>
            <label className="space-y-1 text-[11px] text-zinc-400">
              <span>End (s)</span>
              <input
                type="number"
                step="0.05"
                value={selectedCaption.end}
                onChange={(e) =>
                  onChangeCaptions(
                    captions.map((c, i) => (i === selectedCaptionIdx ? { ...c, end: Number(e.target.value) } : c))
                  )
                }
                className="w-full rounded-lg border border-white/10 bg-[#0D0D0F] px-2.5 py-1.5 font-mono text-xs text-white outline-none"
              />
            </label>
          </div>

          <label className="block space-y-1 text-[11px] text-zinc-400">
            <span>Style Preset</span>
            <select
              value={selectedCaption.style}
              onChange={(e) =>
                onChangeCaptions(
                  captions.map((c, i) =>
                    i === selectedCaptionIdx ? { ...c, style: e.target.value as any } : c
                  )
                )
              }
              className="w-full rounded-lg border border-white/10 bg-[#0D0D0F] px-2.5 py-1.5 text-xs text-white outline-none"
            >
              <option value="Main">Main</option>
              <option value="Highlight">Highlight</option>
              <option value="Badge">Badge</option>
              <option value="Hook">Hook</option>
            </select>
          </label>

          <p className="rounded-lg border border-white/[0.06] bg-[#0D0D0F] p-2.5 text-[11px] text-zinc-500">
            Edits update live on the preview canvas. Open the <strong className="text-zinc-300">Captions</strong> panel
            on the left rail to build the verified FM/Unicode <code className="text-[#2EA8FF]">.ass</code> &amp; glyph proof.
          </p>
        </div>
      </aside>
    );
  }

  // 2. HTML Motion Overlay / Element Selected
  if (activeOverlay) {
    return (
      <aside className="flex h-full w-full flex-col overflow-hidden rounded-xl border border-white/[0.08] bg-[#141416]">
        <div className="flex h-10 shrink-0 items-center justify-between border-b border-white/[0.06] px-3.5">
          <div className="min-w-0">
            <div className="truncate text-xs font-semibold text-zinc-100">{activeOverlay.label}</div>
          </div>
          <div className="flex items-center gap-1">
            <button
              disabled={busy !== null}
              onClick={() => onProofOverlay(activeOverlay)}
              className="rounded-md border border-white/10 bg-[#1B1B1E] p-1 text-zinc-300 hover:text-white"
              title="Render Chromium Proof PNG"
            >
              <Eye className="h-3.5 w-3.5" />
            </button>
            <button
              disabled={busy !== null}
              onClick={() => onBakeOverlay(activeOverlay)}
              className="flex items-center gap-1 rounded-md bg-[#2EA8FF] px-2 py-1 text-[10px] font-bold text-black hover:bg-[#52B8FF]"
              title="Bake overlay onto video with NVENC"
            >
              <Wand2 className="h-3 w-3" /> Bake
            </button>
            <button
              onClick={() => onDeleteOverlay(activeOverlay.id)}
              className="rounded-md p-1 text-zinc-500 hover:text-rose-400"
              title="Delete overlay"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        <div className="flex-1 space-y-3.5 overflow-y-auto p-3.5 text-xs">
          {/* Child Elements Selector Pills */}
          {activeElements.length > 0 && (
            <div className="space-y-1.5">
              <div className="text-[10px] font-medium uppercase tracking-wider text-zinc-500">Editable Layers</div>
              <div className="flex flex-wrap gap-1">
                {activeElements.map((el) => (
                  <button
                    key={el.id}
                    onClick={() => onSelectEl(el.id)}
                    className={`rounded-md px-2 py-1 text-[11px] transition ${
                      selectedElId === el.id
                        ? "bg-[#2EA8FF] font-semibold text-black"
                        : "border border-white/10 bg-[#0D0D0F] text-zinc-300 hover:border-white/20"
                    }`}
                  >
                    {el.label}
                  </button>
                ))}
              </div>
            </div>
          )}

          {selectedEl ? (
            <>
              <div className="flex items-center justify-between border-t border-white/[0.06] pt-3">
                <span className="font-mono text-[10px] text-zinc-400">tweaks.json · {selectedEl.id}</span>
                <button
                  onClick={() =>
                    onApplyElementTweak(
                      activeOverlay.id,
                      selectedEl.id,
                      { dx: 0, dy: 0, scale: 1, rotation: 0, opacity: 1, color: "", font_size: 0 },
                      true
                    )
                  }
                  className="flex items-center gap-1 rounded border border-white/10 px-2 py-0.5 text-[10px] text-zinc-400 hover:text-white"
                >
                  <RotateCcw className="h-2.5 w-2.5" /> Reset
                </button>
              </div>

              {selectedEl.editable_text && (
                <label className="block space-y-1 text-[11px] text-zinc-400">
                  <span>Text Content</span>
                  <textarea
                    rows={2}
                    value={curTweak.text ?? selectedEl.text}
                    onChange={(e) => onApplyElementTweak(activeOverlay.id, selectedEl.id, { text: e.target.value }, false)}
                    onBlur={(e) => onApplyElementTweak(activeOverlay.id, selectedEl.id, { text: e.target.value }, true)}
                    className="w-full rounded-lg border border-white/10 bg-[#0D0D0F] p-2 text-xs text-white outline-none focus:border-[#2EA8FF]"
                  />
                </label>
              )}

              <div className="space-y-2.5 rounded-lg border border-white/[0.06] bg-[#0D0D0F] p-2.5 text-[11px] text-zinc-300">
                <div className="grid grid-cols-2 gap-2.5">
                  <label className="space-y-1">
                    <div className="flex justify-between text-[10px] text-zinc-400">
                      <span>Position X</span>
                      <span className="font-mono text-[#2EA8FF]">{Number(curTweak.dx || 0)}</span>
                    </div>
                    <input
                      type="range"
                      min="-500"
                      max="500"
                      value={Number(curTweak.dx || 0)}
                      onChange={(e) =>
                        onApplyElementTweak(activeOverlay.id, selectedEl.id, { dx: Number(e.target.value) }, false)
                      }
                      onMouseUp={(e) =>
                        onApplyElementTweak(activeOverlay.id, selectedEl.id, { dx: Number(e.currentTarget.value) }, true)
                      }
                      className="w-full"
                    />
                  </label>
                  <label className="space-y-1">
                    <div className="flex justify-between text-[10px] text-zinc-400">
                      <span>Position Y</span>
                      <span className="font-mono text-[#2EA8FF]">{Number(curTweak.dy || 0)}</span>
                    </div>
                    <input
                      type="range"
                      min="-500"
                      max="500"
                      value={Number(curTweak.dy || 0)}
                      onChange={(e) =>
                        onApplyElementTweak(activeOverlay.id, selectedEl.id, { dy: Number(e.target.value) }, false)
                      }
                      onMouseUp={(e) =>
                        onApplyElementTweak(activeOverlay.id, selectedEl.id, { dy: Number(e.currentTarget.value) }, true)
                      }
                      className="w-full"
                    />
                  </label>
                </div>

                <div className="grid grid-cols-2 gap-2.5">
                  <label className="space-y-1">
                    <div className="flex justify-between text-[10px] text-zinc-400">
                      <span>Scale</span>
                      <span className="font-mono text-[#2EA8FF]">{Number(curTweak.scale ?? 1).toFixed(2)}x</span>
                    </div>
                    <input
                      type="range"
                      min="0.4"
                      max="2.2"
                      step="0.02"
                      value={Number(curTweak.scale ?? 1)}
                      onChange={(e) =>
                        onApplyElementTweak(activeOverlay.id, selectedEl.id, { scale: Number(e.target.value) }, false)
                      }
                      onMouseUp={(e) =>
                        onApplyElementTweak(activeOverlay.id, selectedEl.id, { scale: Number(e.currentTarget.value) }, true)
                      }
                      className="w-full"
                    />
                  </label>
                  <label className="space-y-1">
                    <div className="flex justify-between text-[10px] text-zinc-400">
                      <span>Rotate</span>
                      <span className="font-mono text-[#2EA8FF]">{Number(curTweak.rotation || 0)}°</span>
                    </div>
                    <input
                      type="range"
                      min="-45"
                      max="45"
                      value={Number(curTweak.rotation || 0)}
                      onChange={(e) =>
                        onApplyElementTweak(activeOverlay.id, selectedEl.id, { rotation: Number(e.target.value) }, false)
                      }
                      onMouseUp={(e) =>
                        onApplyElementTweak(
                          activeOverlay.id,
                          selectedEl.id,
                          { rotation: Number(e.currentTarget.value) },
                          true
                        )
                      }
                      className="w-full"
                    />
                  </label>
                </div>

                <label className="block space-y-1">
                  <div className="flex justify-between text-[10px] text-zinc-400">
                    <span>Opacity</span>
                    <span className="font-mono text-[#2EA8FF]">{Math.round(Number(curTweak.opacity ?? 1) * 100)}%</span>
                  </div>
                  <input
                    type="range"
                    min="0"
                    max="1"
                    step="0.05"
                    value={Number(curTweak.opacity ?? 1)}
                    onChange={(e) =>
                      onApplyElementTweak(activeOverlay.id, selectedEl.id, { opacity: Number(e.target.value) }, false)
                    }
                    onMouseUp={(e) =>
                      onApplyElementTweak(activeOverlay.id, selectedEl.id, { opacity: Number(e.currentTarget.value) }, true)
                    }
                    className="w-full"
                  />
                </label>

                <div className="grid grid-cols-2 gap-2.5 pt-1">
                  <label className="space-y-1">
                    <span className="text-[10px] text-zinc-400">Text Color</span>
                    <input
                      type="color"
                      value={curTweak.color || "#FFFFFF"}
                      onChange={(e) =>
                        onApplyElementTweak(activeOverlay.id, selectedEl.id, { color: e.target.value }, true)
                      }
                      className="h-7 w-full cursor-pointer rounded border border-white/10 bg-transparent"
                    />
                  </label>
                  <label className="space-y-1">
                    <span className="text-[10px] text-zinc-400">Font Size</span>
                    <input
                      type="number"
                      min="10"
                      max="160"
                      value={Number(curTweak.font_size || Math.round(selectedEl.font_size || 28))}
                      onChange={(e) =>
                        onApplyElementTweak(activeOverlay.id, selectedEl.id, { font_size: Number(e.target.value) }, true)
                      }
                      className="w-full rounded border border-white/10 bg-[#141416] px-2 py-1 font-mono text-xs text-white"
                    />
                  </label>
                </div>
              </div>
            </>
          ) : (
            <p className="rounded-lg border border-dashed border-white/10 p-3 text-center text-[11px] text-zinc-500">
              Click any layer pill above or click directly on the preview canvas to drag, resize, or retype.
            </p>
          )}
        </div>
      </aside>
    );
  }

  // 3. Exact OpenCut Clean Empty State
  return (
    <aside className="flex h-full w-full flex-col items-center justify-center rounded-xl border border-white/[0.08] bg-[#141416] p-6 text-center select-none">
      <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-white/10 bg-[#1B1B1E] text-zinc-400">
        <Sliders className="h-4 w-4" />
      </div>
      <h3 className="mt-3 text-sm font-semibold text-zinc-200">It&apos;s empty here</h3>
      <p className="mt-1 max-w-[220px] text-xs leading-relaxed text-zinc-500">
        Click an element on the canvas or timeline to edit its properties
      </p>
    </aside>
  );
}
