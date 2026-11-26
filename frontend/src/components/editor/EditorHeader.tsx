import { Activity, ArrowLeft, Cpu, Download, Film, RefreshCw, Settings } from "lucide-react";
import type { DoctorInfo, JobSummary, Project, ProjectFile } from "../../types";

interface Props {
  project: Project;
  videoFiles: ProjectFile[];
  activeVideoRel: string;
  onChangeActiveVideo: (rel: string) => void;
  doctor: DoctorInfo | null;
  jobs: JobSummary[];
  hasRunning: boolean;
  onBack: () => void;
  onRefresh: () => void;
  onOpenExport: () => void;
  onOpenSettings: () => void;
}

export function EditorHeader({
  project,
  videoFiles,
  activeVideoRel,
  onChangeActiveVideo,
  doctor,
  jobs,
  hasRunning,
  onBack,
  onRefresh,
  onOpenExport,
  onOpenSettings,
}: Props) {
  const runningCount = jobs.filter((j) => j.status === "running").length;
  const gpuReady = (doctor?.ai_capabilities.cuda_device_count ?? 0) > 0 || doctor?.ffmpeg.h264_nvenc_active;

  return (
    <header className="flex h-11 shrink-0 items-center justify-between bg-[#0A0A0B] px-2.5 select-none">
      {/* Left: App Mark (Back to Projects) + Project Title + Target Clip */}
      <div className="flex min-w-0 items-center gap-2">
        <button
          onClick={onBack}
          className="flex h-7 w-7 items-center justify-center rounded-lg border border-white/10 bg-[#18181B] text-zinc-200 transition hover:bg-zinc-800 hover:text-white"
          title="Back to Projects"
        >
          <Film className="h-3.5 w-3.5 text-[#2EA8FF]" />
        </button>

        <button
          onClick={onBack}
          className="hidden items-center gap-1 rounded-md px-1.5 py-1 text-[11px] text-zinc-400 transition hover:bg-white/5 hover:text-zinc-200 sm:flex"
          title="All projects"
        >
          <ArrowLeft className="h-3 w-3" />
        </button>

        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h1 className="max-w-[220px] truncate text-xs font-semibold text-zinc-100" title={project.host_dir_path}>
              {project.name}
            </h1>
            <span className="hidden rounded bg-white/[0.06] px-1.5 py-0.5 font-mono text-[10px] text-zinc-400 md:inline">
              {project.width || 1920}×{project.height || 1080}
            </span>
          </div>
        </div>

        {videoFiles.length > 1 && (
          <select
            value={activeVideoRel}
            onChange={(e) => onChangeActiveVideo(e.target.value)}
            className="ml-1 max-w-[200px] rounded-md border border-white/10 bg-[#141416] px-2 py-1 text-[11px] text-zinc-300 outline-none hover:border-white/20"
            title="Active timeline source video"
          >
            {videoFiles.map((f) => (
              <option key={f.rel_path} value={f.rel_path}>
                {f.rel_path}
              </option>
            ))}
          </select>
        )}
      </div>

      {/* Right: Running Jobs Pill · GPU Pill · Refresh · Export CTA · Settings */}
      <div className="flex items-center gap-2">
        {runningCount > 0 && (
          <div className="flex items-center gap-1.5 rounded-full border border-amber-500/30 bg-amber-500/10 px-2.5 py-1 text-[11px] font-medium text-amber-300">
            <Activity className="h-3 w-3 animate-pulse" />
            <span>{runningCount} processing</span>
          </div>
        )}

        <div
          className={`hidden items-center gap-1 rounded-full border px-2.5 py-0.5 text-[10px] font-medium lg:flex ${
            gpuReady
              ? "border-emerald-500/25 bg-emerald-500/10 text-emerald-300"
              : "border-white/10 bg-[#141416] text-zinc-400"
          }`}
        >
          <Cpu className="h-3 w-3" />
          <span>{gpuReady ? "RTX CUDA + NVENC" : "CPU"}</span>
        </div>

        <button
          onClick={onRefresh}
          className="flex h-7 w-7 items-center justify-center rounded-lg border border-white/10 bg-[#141416] text-zinc-400 transition hover:border-white/20 hover:text-white"
          title="Refresh workspace"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${hasRunning ? "animate-spin text-[#2EA8FF]" : ""}`} />
        </button>

        <button
          onClick={onOpenExport}
          className="flex h-7 items-center gap-1.5 rounded-lg bg-[#2EA8FF] px-3 text-xs font-semibold text-[#05080D] shadow-sm transition hover:bg-[#52B8FF]"
        >
          <Download className="h-3.5 w-3.5" />
          <span>Export</span>
        </button>

        <button
          onClick={onOpenSettings}
          className="flex h-7 w-7 items-center justify-center rounded-lg border border-white/10 bg-[#141416] text-zinc-400 transition hover:border-white/20 hover:text-white"
          title="Settings & System Doctor"
        >
          <Settings className="h-3.5 w-3.5" />
        </button>
      </div>
    </header>
  );
}
