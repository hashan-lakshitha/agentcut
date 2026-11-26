import { useRef, useState } from "react";
import { Clock, FolderInput, FolderOpen, Link2, Play, Trash2, Upload } from "lucide-react";
import { api } from "../api";
import type { Project } from "../types";

interface Props {
  projects: Project[];
  discoverable: Array<{ folder: string; source_file: string; host_path: string }>;
  onSelectProject: (id: string) => void;
  onRefresh: () => void;
  onNotify: (msg: string, kind?: "ok" | "err") => void;
}

function fmtDur(sec: number | null): string {
  if (!sec || !Number.isFinite(sec)) return "--:--";
  const s = Math.round(sec);
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${m}:${String(rem).padStart(2, "0")}`;
}

export function Dashboard({ projects, discoverable, onSelectProject, onRefresh, onNotify }: Props) {
  const fileRef = useRef<HTMLInputElement | null>(null);
  const [uploadName, setUploadName] = useState("");
  const [uploading, setUploading] = useState(false);

  const [url, setUrl] = useState("");
  const [urlName, setUrlName] = useState("");
  const [downloading, setDownloading] = useState(false);

  const handleFile = async (file: File | undefined) => {
    if (!file) return;
    setUploading(true);
    try {
      const res = await api.uploadProject(file, uploadName || file.name.replace(/\.[^.]+$/, ""));
      setUploadName("");
      onNotify(`Project "${res.project.name}" uploaded & probed.`, "ok");
      onRefresh();
      onSelectProject(res.project.id);
    } catch (e: any) {
      onNotify(e.message, "err");
    } finally {
      setUploading(false);
    }
  };

  const handleDownload = async () => {
    if (!url.trim()) return;
    setDownloading(true);
    try {
      const res = await api.downloadProject(url.trim(), urlName.trim());
      setUrl("");
      setUrlName("");
      onNotify(`Download started for "${res.project.name}" (Job ${res.job.job_id}).`, "ok");
      onRefresh();
      onSelectProject(res.project.id);
    } catch (e: any) {
      onNotify(e.message, "err");
    } finally {
      setDownloading(false);
    }
  };

  const handleImport = async (folder: string) => {
    try {
      const res = await api.importFolder(folder);
      onNotify(`Imported existing folder "${folder}".`, "ok");
      onRefresh();
      onSelectProject(res.project.id);
    } catch (e: any) {
      onNotify(e.message, "err");
    }
  };

  const handleDelete = async (e: React.MouseEvent, proj: Project) => {
    e.stopPropagation();
    if (!confirm(`Remove "${proj.name}" from Studio dashboard? (Source files on disk are kept safe)`)) return;
    try {
      await api.deleteProject(proj.id, false);
      onNotify(`Removed "${proj.name}".`, "ok");
      onRefresh();
    } catch (err: any) {
      onNotify(err.message, "err");
    }
  };

  return (
    <main className="mx-auto max-w-[1440px] space-y-8 px-4 py-7 sm:px-6">
      {/* Create Project Dual Cards */}
      <section className="grid gap-5 lg:grid-cols-2">
        {/* Upload MP4 */}
        <div
          onDragOver={(e) => e.preventDefault()}
          onDrop={(e) => {
            e.preventDefault();
            handleFile(e.dataTransfer.files?.[0]);
          }}
          className="flex flex-col justify-between rounded-2xl border border-dashed border-slate-700 bg-[#131822] p-6 transition hover:border-indigo-500/60"
        >
          <div className="space-y-3">
            <div className="flex items-center gap-2.5">
              <div className="rounded-lg bg-indigo-500/15 p-2 text-indigo-400">
                <Upload className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-white">Upload Local Video</h2>
                <p className="text-xs text-slate-400">Drag & drop MP4/MOV/MKV or pick from your PC</p>
              </div>
            </div>
            <input
              value={uploadName}
              onChange={(e) => setUploadName(e.target.value)}
              placeholder="Optional project title (e.g. Parliament_Budget_Reel)"
              className="w-full rounded-lg border border-slate-700/80 bg-[#0B0E14] px-3 py-2 text-xs text-slate-100 placeholder-slate-500"
            />
          </div>
          <div className="mt-4 flex items-center justify-between">
            <span className="text-[11px] text-slate-500">Stored directly in D:\video\</span>
            <input
              ref={fileRef}
              type="file"
              accept="video/*,audio/*"
              className="hidden"
              onChange={(e) => handleFile(e.target.files?.[0])}
            />
            <button
              disabled={uploading}
              onClick={() => fileRef.current?.click()}
              className="rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50"
            >
              {uploading ? "Uploading..." : "Choose Video File"}
            </button>
          </div>
        </div>

        {/* Download URL */}
        <div className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-[#131822] p-6">
          <div className="space-y-3">
            <div className="flex items-center gap-2.5">
              <div className="rounded-lg bg-emerald-500/15 p-2 text-emerald-400">
                <Link2 className="h-5 w-5" />
              </div>
              <div>
                <h2 className="text-base font-semibold text-white">Import from URL (yt-dlp)</h2>
                <p className="text-xs text-slate-400">YouTube (30–120 min speeches), Facebook Reels, TikTok</p>
              </div>
            </div>
            <input
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://www.youtube.com/watch?v=... or Facebook Reel URL"
              className="w-full rounded-lg border border-slate-700/80 bg-[#0B0E14] px-3 py-2 text-xs text-slate-100 placeholder-slate-500"
            />
            <input
              value={urlName}
              onChange={(e) => setUrlName(e.target.value)}
              placeholder="Optional project name"
              className="w-full rounded-lg border border-slate-700/80 bg-[#0B0E14] px-3 py-2 text-xs text-slate-100 placeholder-slate-500"
            />
          </div>
          <div className="mt-4 flex items-center justify-between">
            <span className="text-[11px] text-slate-500">Runs in background job queue</span>
            <button
              disabled={downloading || !url.trim()}
              onClick={handleDownload}
              className="rounded-lg bg-emerald-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-emerald-500 disabled:opacity-50"
            >
              {downloading ? "Starting..." : "Download & Open"}
            </button>
          </div>
        </div>
      </section>

      {/* Studio Projects Grid */}
      <section className="space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
            Studio Projects ({projects.length})
          </h2>
        </div>

        {projects.length === 0 ? (
          <div className="rounded-2xl border border-slate-800/80 bg-[#131822]/60 p-10 text-center">
            <FolderOpen className="mx-auto mb-3 h-8 w-8 text-slate-600" />
            <p className="text-sm font-medium text-slate-300">No projects yet</p>
            <p className="mt-1 text-xs text-slate-500">Upload a video, paste a YouTube/Reel URL, or import an existing folder below.</p>
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {projects.map((p) => (
              <div
                key={p.id}
                onClick={() => onSelectProject(p.id)}
                className="group cursor-pointer rounded-xl border border-slate-800 bg-[#131822] p-4 transition hover:border-indigo-500/50 hover:bg-[#171D2A]"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <h3 className="truncate text-sm font-semibold text-white group-hover:text-indigo-300">{p.name}</h3>
                    <p className="mt-0.5 truncate text-[11px] text-slate-500">{p.host_dir_path}</p>
                  </div>
                  <button
                    onClick={(e) => handleDelete(e, p)}
                    className="rounded p-1 text-slate-600 opacity-0 transition hover:bg-red-500/15 hover:text-red-400 group-hover:opacity-100"
                    title="Remove from list"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>

                <div className="mt-4 flex flex-wrap items-center gap-2 text-[11px] text-slate-400">
                  <span className="flex items-center gap-1 rounded bg-slate-800/90 px-2 py-0.5">
                    <Clock className="h-3 w-3" /> {fmtDur(p.duration_s)}
                  </span>
                  {p.width && p.height && (
                    <span className="rounded bg-slate-800/90 px-2 py-0.5">
                      {p.width}×{p.height}
                    </span>
                  )}
                  <span
                    className={`rounded px-2 py-0.5 font-medium ${
                      p.status === "ready"
                        ? "bg-emerald-500/15 text-emerald-300"
                        : "bg-amber-500/15 text-amber-300"
                    }`}
                  >
                    {p.status}
                  </span>
                  <span className="ml-auto flex items-center gap-1 font-medium text-indigo-400 opacity-0 transition group-hover:opacity-100">
                    Open <Play className="h-3 w-3" />
                  </span>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Discoverable D:\video folders */}
      {discoverable.length > 0 && (
        <section className="space-y-3">
          <h2 className="text-sm font-semibold uppercase tracking-wider text-slate-400">
            Existing Folders in Workspace (1-Click Import)
          </h2>
          <div className="flex flex-wrap gap-2">
            {discoverable.map((d) => (
              <button
                key={d.folder}
                onClick={() => handleImport(d.folder)}
                className="flex items-center gap-2 rounded-lg border border-slate-800 bg-[#131822] px-3 py-2 text-xs text-slate-300 transition hover:border-indigo-500/50 hover:text-white"
              >
                <FolderInput className="h-3.5 w-3.5 text-indigo-400" />
                <span>{d.folder}</span>
                <span className="text-[10px] text-slate-500">({d.source_file})</span>
              </button>
            ))}
          </div>
        </section>
      )}
    </main>
  );
}
