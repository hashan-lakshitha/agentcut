import { useEffect, useRef, useState } from "react";
import { Palette, Plus, Save, Upload } from "lucide-react";
import { api } from "../../../api";
import type { BrandKit, MotionTemplate } from "../../../types";

interface Props {
  projectId: string;
  currentTime: number;
  brandkit?: BrandKit;
  onOverlayCreated: (overlayId: string) => void;
  onRefresh: () => Promise<void>;
  onNotify: (msg: string, kind?: "ok" | "err") => void;
}

export function MotionPanel({ projectId, currentTime, brandkit, onOverlayCreated, onRefresh, onNotify }: Props) {
  const [templates, setTemplates] = useState<MotionTemplate[]>([]);
  const [category, setCategory] = useState<string>("all");
  const [selected, setSelected] = useState<MotionTemplate | null>(null);
  const [slots, setSlots] = useState<Record<string, string>>({});
  const [durS, setDurS] = useState(5.0);
  const [showBrand, setShowBrand] = useState(false);
  const [bkDraft, setBkDraft] = useState<BrandKit | null>(brandkit || null);
  const [customFonts, setCustomFonts] = useState<Array<{ filename: string; family: string }>>([]);
  const fontInputRef = useRef<HTMLInputElement | null>(null);
  const [busy, setBusy] = useState(false);

  const visibleTemplates = category === "all" ? templates : templates.filter((t) => t.category === category);

  useEffect(() => {
    api.fonts().then((r) => setCustomFonts(r.custom_fonts || [])).catch(() => {});
  }, []);

  useEffect(() => {
    api
      .listTemplates()
      .then((r) => {
        setTemplates(r.templates || []);
        if (r.templates?.length && !selected) {
          setSelected(r.templates[0]);
          setSlots({ ...r.templates[0].slots });
          setDurS(r.templates[0].default_duration_s);
        }
      })
      .catch(() => {});
  }, []);

  useEffect(() => {
    if (brandkit) setBkDraft(brandkit);
  }, [brandkit]);

  const applyTemplate = async () => {
    if (!selected) return;
    setBusy(true);
    try {
      const res = await api.applyOverlay(projectId, {
        template_id: selected.id,
        params: slots,
        start_s: Number(currentTime.toFixed(2)),
        duration_s: durS,
      });
      onOverlayCreated(res.overlay.id);
      onNotify(`Added "${res.overlay.label}" at ${currentTime.toFixed(1)}s — drag it directly on canvas!`, "ok");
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
        <div className="flex items-center gap-1.5">
          <span className="text-xs font-semibold text-zinc-200">Text &amp; Motion</span>
          <span className="rounded bg-amber-500/15 px-1.5 py-0.5 text-[9px] font-bold text-amber-300">
            {(bkDraft?.fonts?.sinhala_font_mode || "fm") === "fm" ? "FM" : "UNI"}
          </span>
        </div>
        <button
          onClick={() => setShowBrand((v) => !v)}
          className={`flex items-center gap-1 rounded-md px-2 py-0.5 text-[10px] font-medium transition ${
            showBrand ? "bg-[#2EA8FF]/20 text-[#2EA8FF]" : "text-zinc-400 hover:text-white"
          }`}
        >
          <Palette className="h-3 w-3" /> BrandKit &amp; FM
        </button>
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto p-3 text-xs">
        {showBrand && bkDraft && (
          <div className="space-y-2.5 rounded-xl border border-white/10 bg-[#0D0D0F] p-2.5">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-zinc-400">BrandKit &amp; Sinhala FM Font</div>
            <input
              value={bkDraft.channel_name}
              onChange={(e) => setBkDraft({ ...bkDraft, channel_name: e.target.value })}
              placeholder="Channel name"
              className="w-full rounded-md border border-white/10 bg-[#141416] px-2 py-1 text-xs text-white"
            />
            <div className="space-y-1">
              <div className="text-[10px] text-zinc-400">Sinhala Rendering Engine</div>
              <div className="grid grid-cols-2 gap-1.5">
                <button
                  type="button"
                  onClick={() =>
                    setBkDraft({ ...bkDraft, fonts: { ...bkDraft.fonts, sinhala_font_mode: "fm" } })
                  }
                  className={`rounded-md border px-2 py-1 text-[10px] font-semibold transition ${
                    (bkDraft.fonts.sinhala_font_mode || "fm") === "fm"
                      ? "border-amber-400 bg-amber-500/20 text-amber-200"
                      : "border-white/10 bg-[#141416] text-zinc-400"
                  }`}
                >
                  FM Legacy (Broadcast)
                </button>
                <button
                  type="button"
                  onClick={() =>
                    setBkDraft({ ...bkDraft, fonts: { ...bkDraft.fonts, sinhala_font_mode: "unicode" } })
                  }
                  className={`rounded-md border px-2 py-1 text-[10px] font-semibold transition ${
                    bkDraft.fonts.sinhala_font_mode === "unicode"
                      ? "border-[#2EA8FF] bg-[#2EA8FF]/20 text-[#2EA8FF]"
                      : "border-white/10 bg-[#141416] text-zinc-400"
                  }`}
                >
                  Unicode (Noto Sans)
                </button>
              </div>
            </div>

            {(bkDraft.fonts.sinhala_font_mode || "fm") === "fm" && (
              <div className="space-y-1.5">
                <div className="flex items-center justify-between text-[10px] text-zinc-400">
                  <span>FM Font (.ttf / .otf)</span>
                  <button
                    type="button"
                    onClick={() => fontInputRef.current?.click()}
                    className="flex items-center gap-1 text-[#2EA8FF] hover:underline"
                  >
                    <Upload className="h-2.5 w-2.5" /> Upload FM Font
                  </button>
                  <input
                    ref={fontInputRef}
                    type="file"
                    accept=".ttf,.otf"
                    className="hidden"
                    onChange={async (e) => {
                      const f = e.target.files?.[0];
                      if (!f) return;
                      try {
                        const r = await api.uploadFont(f);
                        setCustomFonts(r.fonts.custom_fonts || []);
                        setBkDraft({ ...bkDraft, fonts: { ...bkDraft.fonts, sinhala_fm: f.name } });
                        onNotify(`Uploaded FM font "${f.name}"! Click Save BrandKit to apply.`, "ok");
                      } catch (err: any) {
                        onNotify(err.message, "err");
                      }
                    }}
                  />
                </div>
                <select
                  value={bkDraft.fonts.sinhala_fm || "FMRashmee x.ttf"}
                  onChange={(e) =>
                    setBkDraft({ ...bkDraft, fonts: { ...bkDraft.fonts, sinhala_fm: e.target.value } })
                  }
                  className="w-full rounded-md border border-white/10 bg-[#141416] px-2 py-1.5 text-[11px] text-white"
                >
                  {customFonts.length === 0 && <option value="FMRashmee x.ttf">FMRashmee x.ttf</option>}
                  {customFonts.map((f) => (
                    <option key={f.filename} value={f.filename}>
                      {f.family} ({f.filename})
                    </option>
                  ))}
                </select>
                <p className="text-[10px] text-zinc-500">
                  Type normal Sinhala Unicode — ispili/papili auto-convert to FM glyphs while English &amp; numbers stay crisp!
                </p>
              </div>
            )}

            <div className="grid grid-cols-2 gap-2">
              <label className="flex items-center gap-1.5 text-[10px] text-zinc-400">
                <input
                  type="color"
                  value={bkDraft.colors.primary}
                  onChange={(e) => setBkDraft({ ...bkDraft, colors: { ...bkDraft.colors, primary: e.target.value } })}
                  className="h-6 w-7 cursor-pointer rounded border border-white/10 bg-transparent"
                />
                Primary
              </label>
              <label className="flex items-center gap-1.5 text-[10px] text-zinc-400">
                <input
                  type="color"
                  value={bkDraft.colors.accent}
                  onChange={(e) => setBkDraft({ ...bkDraft, colors: { ...bkDraft.colors, accent: e.target.value } })}
                  className="h-6 w-7 cursor-pointer rounded border border-white/10 bg-transparent"
                />
                Accent
              </label>
            </div>
            <button
              onClick={async () => {
                await api.saveBrandKit(projectId, bkDraft);
                onNotify("BrandKit & FM font settings saved.", "ok");
                await onRefresh();
              }}
              className="flex w-full items-center justify-center gap-1 rounded-md bg-white/10 py-1.5 text-[11px] font-semibold text-white hover:bg-white/15"
            >
              <Save className="h-3 w-3" /> Save BrandKit
            </button>
          </div>
        )}

        {/* Category Filter Pills (12 Templates: 3D, Data Viz, Social, Broadcast, Explainer) */}
        <div className="flex flex-wrap gap-1">
          {[
            { id: "all", label: `All (${templates.length})` },
            { id: "3d", label: "3D" },
            { id: "data_viz", label: "Data Viz" },
            { id: "social_reel", label: "Reels" },
            { id: "broadcast", label: "Broadcast" },
            { id: "explainer", label: "Explainer" },
          ].map((cat) => (
            <button
              key={cat.id}
              onClick={() => setCategory(cat.id)}
              className={`rounded-full px-2 py-0.5 text-[10px] font-medium transition ${
                category === cat.id
                  ? "bg-[#2EA8FF] text-[#05080D]"
                  : "border border-white/10 bg-[#0D0D0F] text-zinc-400 hover:text-white"
              }`}
            >
              {cat.label}
            </button>
          ))}
        </div>

        {/* Template Grid */}
        <div className="grid grid-cols-2 gap-1.5">
          {visibleTemplates.map((tpl) => {
            const isSel = selected?.id === tpl.id;
            const is3d = tpl.category === "3d";
            return (
              <button
                key={tpl.id}
                onClick={() => {
                  setSelected(tpl);
                  setSlots({ ...tpl.slots });
                  setDurS(tpl.default_duration_s);
                }}
                className={`rounded-lg border p-2 text-left transition ${
                  isSel
                    ? "border-[#2EA8FF] bg-[#2EA8FF]/10 text-white"
                    : "border-white/[0.07] bg-[#0D0D0F] text-zinc-300 hover:border-white/15"
                }`}
              >
                <div className="truncate text-[11px] font-semibold">{tpl.name.replace("Sri Lanka ", "")}</div>
                <div className="mt-0.5 flex items-center gap-1 text-[9px] uppercase">
                  <span className={is3d ? "font-bold text-[#2EA8FF]" : "text-zinc-500"}>
                    {tpl.category.replace("_", " ")}
                  </span>
                </div>
              </button>
            );
          })}
        </div>

        {/* Editable Slot Inputs */}
        {selected && (
          <div className="space-y-2 rounded-xl border border-white/[0.07] bg-[#0D0D0F] p-2.5">
            <div className="text-[10px] text-zinc-400">{selected.description}</div>
            {Object.keys(selected.slots).map((k) => (
              <label key={k} className="block space-y-1 text-[10px] text-zinc-400">
                <span className="capitalize">{k.replace(/_/g, " ")}</span>
                <input
                  value={slots[k] ?? ""}
                  onChange={(e) => setSlots((prev) => ({ ...prev, [k]: e.target.value }))}
                  className="w-full rounded-md border border-white/10 bg-[#141416] px-2 py-1.5 text-xs text-white outline-none focus:border-[#2EA8FF]"
                />
              </label>
            ))}

            <div className="flex items-center justify-between pt-1 text-[11px] text-zinc-400">
              <span>At {currentTime.toFixed(1)}s · Duration</span>
              <div className="flex items-center gap-1">
                <input
                  type="number"
                  step="0.5"
                  min="0.5"
                  value={durS}
                  onChange={(e) => setDurS(Number(e.target.value))}
                  className="w-14 rounded border border-white/10 bg-[#141416] px-1.5 py-0.5 text-right font-mono text-xs text-white"
                />
                <span>s</span>
              </div>
            </div>

            <button
              disabled={busy}
              onClick={applyTemplate}
              className="flex w-full items-center justify-center gap-1.5 rounded-lg bg-[#2EA8FF] py-2 text-xs font-bold text-black hover:bg-[#52B8FF] disabled:opacity-50"
            >
              <Plus className="h-3.5 w-3.5" /> Add to Timeline
            </button>
          </div>
        )}
      </div>
    </div>
  );
}
