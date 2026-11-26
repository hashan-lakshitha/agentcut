import { useState } from "react";
import { Clapperboard, Download, ShieldCheck, X } from "lucide-react";
import { api } from "../../api";
import type { ColorGradeConfig, Project, ProjectFile, QCReport } from "../../types";

interface Props {
  open: boolean;
  project: Project;
  activeVideoRel: string;
  assFiles: ProjectFile[];
  defaultAssRel: string;
  enabledOverlaysCount: number;
  colorGrade: ColorGradeConfig;
  onClose: () => void;
  onRefresh: () => Promise<void>;
  onNotify: (msg: string, kind?: "ok" | "err") => void;
}

export function ExportModal({
  open,
  project,
  activeVideoRel,
  assFiles,
  defaultAssRel,
  enabledOverlaysCount,
  colorGrade,
  onClose,
  onRefresh,
  onNotify,
}: Props) {
  const [outputName, setOutputName] = useState("master_export.mp4");
  const [assRel, setAssRel] = useState(defaultAssRel);
  const [includeOverlays, setIncludeOverlays] = useState(true);
  const [addScrim, setAddScrim] = useState(true);
  const [sparePip, setSparePip] = useState(false);
  const [progressBar, setProgressBar] = useState(true);
  const [busy, setBusy] = useState<string | null>(null);
  const [qcReport, setQcReport] = useState<QCReport | null>(null);

  if (!open) return null;

  const handleRender = async () => {
    setBusy("render");
    try {
      await api.renderMaster(project.id, {
        target_file: activeVideoRel || undefined,
        ass_file: assRel || null,
        output_name: outputName,
        include_overlays: includeOverlays,
        color_preset: colorGrade.preset || "broadcast_lift",
        lut_name: colorGrade.lut_name || null,
        color_adjust: {
          exposure: colorGrade.exposure,
          contrast: colorGrade.contrast,
          saturation: colorGrade.saturation,
          warmth: colorGrade.warmth,
          gamma: colorGrade.gamma,
          vignette: colorGrade.vignette,
        },
        add_bottom_scrim: addScrim,
        scrim_spare_right_pip: sparePip,
        progress_bar_color: progressBar ? "#F5B041" : null,
        normalize_lufs: -14.0,
        run_qc: true,
      });
      onNotify(
        `Unified Master Export started (${includeOverlays ? enabledOverlaysCount : 0} overlays + LUT + -14 LUFS + ASS last)!`,
        "ok"
      );
      await onRefresh();
      onClose();
    } catch (e: any) {
      onNotify(e.message, "err");
    } finally {
      setBusy(null);
    }
  };

  const handleQc = async () => {
    setBusy("qc");
    try {
      const res = await api.qualityCheck(project.id, activeVideoRel || undefined);
      setQcReport(res.qc);
      onNotify(`Native QC Score: ${res.qc.overall_score}/100`, "ok");
    } catch (e: any) {
      onNotify(e.message, "err");
    } finally {
      setBusy(null);
    }
  };

  const handleOtio = async () => {
    setBusy("otio");
    try {
      const res = await api.exportOtio(project.id, project.name);
      window.open(res.download_url, "_blank");
      onNotify("Exported DaVinci Resolve .otio timeline (with markers & overlays)!", "ok");
    } catch (e: any) {
      onNotify(e.message, "err");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4 backdrop-blur-sm">
      <div className="w-full max-w-2xl overflow-hidden rounded-2xl border border-white/10 bg-[#141416] shadow-2xl">
        <div className="flex items-center justify-between border-b border-white/[0.08] px-5 py-3.5">
          <div className="flex items-center gap-2">
            <Clapperboard className="h-4 w-4 text-[#2EA8FF]" />
            <h2 className="text-sm font-semibold text-white">Export Master, Native QC &amp; NLE Handoff</h2>
          </div>
          <button onClick={onClose} className="rounded-lg p-1 text-zinc-400 hover:bg-white/5 hover:text-white">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="grid gap-5 p-5 md:grid-cols-2">
          {/* Left: Render Settings */}
          <div className="space-y-3 text-xs">
            <div className="text-[11px] font-semibold uppercase tracking-wider text-zinc-400">Broadcast Master MP4</div>
            <label className="block space-y-1 text-zinc-300">
              <span>Output Filename</span>
              <input
                value={outputName}
                onChange={(e) => setOutputName(e.target.value)}
                className="w-full rounded-lg border border-white/10 bg-[#0D0D0F] px-3 py-2 text-xs text-white outline-none focus:border-[#2EA8FF]"
              />
            </label>

            <label className="block space-y-1 text-zinc-300">
              <span>Subtitles (.ass burned LAST)</span>
              <select
                value={assRel}
                onChange={(e) => setAssRel(e.target.value)}
                className="w-full rounded-lg border border-white/10 bg-[#0D0D0F] px-3 py-2 text-xs text-white outline-none"
              >
                <option value="">No burned subtitles</option>
                {assFiles.map((f) => (
                  <option key={f.rel_path} value={f.rel_path}>
                    {f.rel_path}
                  </option>
                ))}
              </select>
            </label>

            <div className="rounded-lg border border-white/[0.06] bg-[#0D0D0F] p-2.5 text-[11px] text-zinc-400">
              Active Grade: <strong className="text-zinc-200">{colorGrade.preset}</strong>
              {colorGrade.lut_name ? (
                <>
                  {" "}
                  + <strong className="text-[#2EA8FF]">{colorGrade.lut_name}</strong>
                </>
              ) : null}
            </div>

            <div className="space-y-1.5 text-zinc-300">
              <label className="flex items-center gap-2 font-medium text-[#2EA8FF]">
                <input type="checkbox" checked={includeOverlays} onChange={(e) => setIncludeOverlays(e.target.checked)} />
                Composite all enabled HTML Overlays ({enabledOverlaysCount})
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={addScrim} onChange={(e) => setAddScrim(e.target.checked)} />
                Bottom caption readability scrim
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={sparePip} onChange={(e) => setSparePip(e.target.checked)} />
                Spare bottom-right Sign-Language PiP
              </label>
              <label className="flex items-center gap-2">
                <input type="checkbox" checked={progressBar} onChange={(e) => setProgressBar(e.target.checked)} />
                Animated top gold progress bar
              </label>
            </div>

            <button
              disabled={busy !== null}
              onClick={handleRender}
              className="flex w-full items-center justify-center gap-1.5 rounded-lg bg-[#2EA8FF] py-2.5 text-xs font-bold text-black hover:bg-[#52B8FF] disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" /> {busy === "render" ? "Starting..." : "Render Master MP4"}
            </button>
          </div>

          {/* Right: Native QC + DaVinci OTIO */}
          <div className="space-y-3 border-t border-white/[0.07] pt-4 text-xs md:border-t-0 md:border-l md:pl-5 md:pt-0">
            <div className="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-wider text-zinc-400">
              <ShieldCheck className="h-3.5 w-3.5 text-emerald-400" /> Quality Gate &amp; NLE Export
            </div>
            <p className="text-[11px] text-zinc-400">
              Verify brightness, contrast, skin-safe saturation, -14 LUFS loudness, and exact A/V sync before publishing.
            </p>
            <div className="flex gap-2">
              <button
                disabled={busy !== null}
                onClick={handleQc}
                className="flex-1 rounded-lg bg-emerald-600 py-2 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
              >
                {busy === "qc" ? "Checking..." : "Run Native QC"}
              </button>
              <button
                disabled={busy !== null}
                onClick={handleOtio}
                className="rounded-lg border border-white/10 bg-[#1B1B1E] px-3 py-2 text-xs font-semibold text-zinc-200 hover:bg-zinc-800 disabled:opacity-50"
              >
                Export .otio
              </button>
            </div>

            {qcReport && (
              <div className="space-y-2 rounded-xl border border-white/[0.08] bg-[#0D0D0F] p-3">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-white">Overall Score</span>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-bold ${
                      qcReport.overall_score >= 85
                        ? "bg-emerald-500/20 text-emerald-300"
                        : "bg-amber-500/20 text-amber-300"
                    }`}
                  >
                    {qcReport.overall_score} / 100
                  </span>
                </div>
                <div className="space-y-1">
                  {qcReport.checks.map((ck) => (
                    <div key={ck.name} className="flex items-center justify-between text-[11px]">
                      <span className="text-zinc-400">{ck.name}</span>
                      <span className={ck.status === "pass" ? "text-emerald-300" : "text-amber-300"}>
                        {String(ck.value)}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
