import { Activity, Cpu, Film, LogOut, Settings } from "lucide-react";
import type { DoctorInfo, JobSummary } from "../types";

interface Props {
  doctor: DoctorInfo | null;
  activeJobs: JobSummary[];
  authEnabled: boolean;
  onGoHome: () => void;
  onOpenSettings: () => void;
  onLogout: () => void;
}

export function Header({ doctor, activeJobs, authEnabled, onGoHome, onOpenSettings, onLogout }: Props) {
  const gpuCount = doctor?.ai_capabilities.cuda_device_count ?? 0;
  const nvenc = doctor?.ffmpeg.h264_nvenc_active ?? false;
  const runningCount = activeJobs.filter((j) => j.status === "running").length;

  return (
    <header className="sticky top-0 z-30 border-b border-slate-800/80 bg-[#0B0E14]/90 backdrop-blur-md">
      <div className="mx-auto flex h-14 max-w-[1600px] items-center justify-between px-4 sm:px-6">
        <button
          onClick={onGoHome}
          className="flex items-center gap-2.5 text-left transition hover:opacity-90"
        >
          <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-gradient-to-br from-indigo-500 to-violet-600 shadow-lg shadow-indigo-500/20">
            <Film className="h-4 w-4 text-white" />
          </div>
          <div>
            <div className="flex items-center gap-2">
              <span className="text-sm font-bold tracking-tight text-white">Video Agent Studio</span>
              <span className="rounded bg-slate-800 px-1.5 py-0.5 text-[10px] font-semibold text-indigo-300">
                v{doctor?.version ?? "1.0.0"}
              </span>
            </div>
            <p className="text-[11px] text-slate-400">Sinhala / Tamil / EN AI Video Studio + MCP</p>
          </div>
        </button>

        <div className="flex items-center gap-2.5">
          {runningCount > 0 && (
            <div className="flex items-center gap-1.5 rounded-full border border-amber-500/30 bg-amber-500/10 px-3 py-1 text-xs font-medium text-amber-300">
              <Activity className="h-3.5 w-3.5 animate-pulse" />
              <span>{runningCount} running</span>
            </div>
          )}

          <div
            className={`hidden items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium sm:flex ${
              gpuCount > 0 || nvenc
                ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-300"
                : "border-slate-700 bg-slate-800/70 text-slate-300"
            }`}
          >
            <Cpu className="h-3.5 w-3.5" />
            <span>{gpuCount > 0 ? `CUDA GPU${nvenc ? " + NVENC" : ""}` : "CPU Mode"}</span>
          </div>

          <button
            onClick={onOpenSettings}
            className="flex items-center gap-1.5 rounded-lg border border-slate-700/80 bg-slate-800/70 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-slate-600 hover:bg-slate-800"
          >
            <Settings className="h-3.5 w-3.5" />
            <span>Settings & Doctor</span>
          </button>

          {authEnabled && (
            <button
              onClick={onLogout}
              className="rounded-lg border border-slate-800 p-1.5 text-slate-400 transition hover:border-red-500/40 hover:text-red-300"
              title="Sign out"
            >
              <LogOut className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
