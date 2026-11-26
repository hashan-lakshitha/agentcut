import { useEffect, useRef, useState } from "react";
import { RotateCcw, Save, SlidersHorizontal, Upload } from "lucide-react";
import { api } from "../../../api";
import type { ColorGradeConfig, LutItem } from "../../../types";

interface Props {
  projectId: string;
  grade: ColorGradeConfig;
  onChangeGrade: (next: ColorGradeConfig) => void;
  onSaveGrade: (next: ColorGradeConfig) => Promise<void>;
  onNotify: (msg: string, kind?: "ok" | "err") => void;
}

const DEFAULT_GRADE: ColorGradeConfig = {
  preset: "broadcast_lift",
  lut_name: "",
  lut_intensity: 1.0,
  exposure: 0,
  contrast: 1,
  saturation: 1,
  warmth: 0,
  gamma: 1,
  vignette: 0,
};

export function AdjustPanel({ grade, onChangeGrade, onSaveGrade, onNotify }: Props) {
  const [luts, setLuts] = useState<LutItem[]>([]);
  const [saving, setSaving] = useState(false);
  const fileRef = useRef<HTMLInputElement | null>(null);

  useEffect(() => {
    api.listLuts().then((r) => setLuts(r.luts || [])).catch(() => {});
  }, []);

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="flex h-10 shrink-0 items-center justify-between border-b border-white/[0.06] px-3">
        <span className="flex items-center gap-1.5 text-xs font-semibold text-zinc-200">
          <SlidersHorizontal className="h-3.5 w-3.5 text-[#2EA8FF]" /> Color &amp; .cube LUTs
        </span>
        <button
          onClick={() => onChangeGrade({ ...DEFAULT_GRADE })}
          className="rounded p-1 text-zinc-400 hover:text-white"
          title="Reset color adjustments"
        >
          <RotateCcw className="h-3.5 w-3.5" />
        </button>
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto p-3 text-xs">
        <div className="space-y-2 rounded-xl border border-white/[0.07] bg-[#0D0D0F] p-2.5">
          <label className="block space-y-1 text-[10px] text-zinc-400">
            <span>Base Grade Preset</span>
            <select
              value={grade.preset}
              onChange={(e) => onChangeGrade({ ...grade, preset: e.target.value })}
              className="w-full rounded-md border border-white/10 bg-[#141416] px-2 py-1.5 text-xs text-white"
            >
              <option value="none">None (Raw / LUT Only)</option>
              <option value="broadcast_lift">Broadcast Lift</option>
              <option value="reel_balance">Reel Balance (Skin-safe)</option>
              <option value="cinematic_warm">Cinematic Warm</option>
            </select>
          </label>

          <label className="block space-y-1 text-[10px] text-zinc-400">
            <div className="flex items-center justify-between">
              <span>.cube 3D LUT</span>
              <button
                onClick={() => fileRef.current?.click()}
                className="flex items-center gap-1 text-[#2EA8FF] hover:underline"
              >
                <Upload className="h-2.5 w-2.5" /> Upload
              </button>
            </div>
            <input
              ref={fileRef}
              type="file"
              accept=".cube"
              className="hidden"
              onChange={async (e) => {
                const f = e.target.files?.[0];
                if (!f) return;
                try {
                  const r = await api.uploadLut(f);
                  setLuts(r.luts || []);
                  onNotify(`Uploaded LUT "${f.name}".`, "ok");
                } catch (err: any) {
                  onNotify(err.message, "err");
                }
              }}
            />
            <select
              value={grade.lut_name}
              onChange={(e) => onChangeGrade({ ...grade, lut_name: e.target.value })}
              className="w-full rounded-md border border-white/10 bg-[#141416] px-2 py-1.5 text-xs text-white"
            >
              <option value="">No 3D LUT</option>
              {luts.map((l) => (
                <option key={l.filename} value={l.filename}>
                  {l.title}
                </option>
              ))}
            </select>
          </label>
        </div>

        <div className="space-y-2.5 rounded-xl border border-white/[0.07] bg-[#0D0D0F] p-3 text-[11px] text-zinc-300">
          {(
            [
              ["Exposure", "exposure", -0.3, 0.3, 0.01],
              ["Contrast", "contrast", 0.7, 1.5, 0.02],
              ["Saturation", "saturation", 0, 1.6, 0.02],
              ["Warmth", "warmth", -0.2, 0.2, 0.01],
              ["Gamma", "gamma", 0.7, 1.5, 0.02],
              ["Vignette", "vignette", 0, 1.0, 0.05],
            ] as const
          ).map(([label, key, min, max, step]) => (
            <label key={key} className="block space-y-1">
              <div className="flex justify-between text-[10px] text-zinc-400">
                <span>{label}</span>
                <span className="font-mono text-[#2EA8FF]">{Number(grade[key]).toFixed(2)}</span>
              </div>
              <input
                type="range"
                min={min}
                max={max}
                step={step}
                value={Number(grade[key])}
                onChange={(e) => onChangeGrade({ ...grade, [key]: Number(e.target.value) })}
                className="w-full"
              />
            </label>
          ))}
        </div>

        <button
          disabled={saving}
          onClick={async () => {
            setSaving(true);
            try {
              await onSaveGrade(grade);
              onNotify("Color grade & .cube LUT saved (applied on Export).", "ok");
            } finally {
              setSaving(false);
            }
          }}
          className="flex w-full items-center justify-center gap-1.5 rounded-lg bg-[#2EA8FF] py-2 text-xs font-bold text-black hover:bg-[#52B8FF] disabled:opacity-50"
        >
          <Save className="h-3.5 w-3.5" /> {saving ? "Saving..." : "Save Color Grade"}
        </button>
      </div>
    </div>
  );
}
