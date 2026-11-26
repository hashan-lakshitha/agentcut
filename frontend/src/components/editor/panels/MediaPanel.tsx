import { useState } from "react";
import { Download, FileAudio, FileText, Film, Image as ImageIcon, Mic, Search, Sparkles } from "lucide-react";
import { api } from "../../../api";
import type { JobSummary, ProjectFile } from "../../../types";

interface Props {
  projectId: string;
  files: ProjectFile[];
  jobs: JobSummary[];
  activeVideoRel: string;
  onSelectVideo: (rel: string) => void;
  onRefresh: () => Promise<void>;
  onNotify: (msg: string, kind?: "ok" | "err") => void;
}

function fmtSize(bytes: number): string {
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

export function MediaPanel({ projectId, files, jobs, activeVideoRel, onSelectVideo, onRefresh, onNotify }: Props) {
  const [sub, setSub] = useState<"assets" | "broll" | "tts" | "jobs">("assets");
  const [brollQuery, setBrollQuery] = useState("");
  const [ttsText, setTtsText] = useState("");
  const [ttsVoice, setTtsVoice] = useState("si_female");
  const [busy, setBusy] = useState<string | null>(null);

  const run = async (key: string, fn: () => Promise<void>) => {
    setBusy(key);
    try {
      await fn();
      await onRefresh();
    } catch (e: any) {
      onNotify(e.message, "err");
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="flex h-full flex-col overflow-hidden">
      {/* Panel Header */}
      <div className="flex h-10 shrink-0 items-center justify-between border-b border-white/[0.06] px-3">
        <span className="text-xs font-semibold text-zinc-200">Assets</span>
        <div className="flex gap-1">
          {(["assets", "broll", "tts", "jobs"] as const).map((k) => (
            <button
              key={k}
              onClick={() => setSub(k)}
              className={`rounded-md px-2 py-0.5 text-[10px] font-medium capitalize transition ${
                sub === k ? "bg-[#2EA8FF]/20 text-[#2EA8FF]" : "text-zinc-500 hover:text-zinc-200"
              }`}
            >
              {k === "tts" ? "TTS" : k}
            </button>
          ))}
        </div>
      </div>

      {/* Panel Body */}
      <div className="flex-1 space-y-2.5 overflow-y-auto p-3 text-xs">
        {sub === "assets" && (
          <>
            <div className="flex gap-1.5">
              <button
                disabled={busy !== null}
                onClick={() =>
                  run("probe", async () => {
                    await api.probeProject(projectId, activeVideoRel || undefined);
                    onNotify("Deep probe & loudness scan completed.", "ok");
                  })
                }
                className="flex flex-1 items-center justify-center gap-1 rounded-lg border border-white/10 bg-[#1B1B1E] py-1.5 text-[11px] font-medium text-zinc-200 hover:bg-zinc-800"
              >
                <Sparkles className="h-3 w-3 text-[#2EA8FF]" /> Deep Probe
              </button>
              <button
                disabled={busy !== null}
                onClick={() =>
                  run("inspect", async () => {
                    await api.inspectProject(projectId, {
                      target_file: activeVideoRel || undefined,
                      contact_sheet: true,
                      extract_audio_chunks: true,
                    });
                    onNotify("Contact sheet & MP3 inspection job started.", "ok");
                  })
                }
                className="flex-1 rounded-lg border border-white/10 bg-[#1B1B1E] py-1.5 text-[11px] font-medium text-zinc-300 hover:bg-zinc-800"
              >
                Contact Sheet
              </button>
            </div>

            <div className="space-y-1">
              {files.map((f) => {
                const isActive = f.rel_path === activeVideoRel;
                return (
                  <div
                    key={f.rel_path}
                    className={`flex items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5 transition ${
                      isActive
                        ? "border-[#2EA8FF]/50 bg-[#2EA8FF]/10"
                        : "border-white/[0.05] bg-[#0D0D0F] hover:border-white/15"
                    }`}
                  >
                    <button
                      onClick={() => {
                        if (f.kind === "video") onSelectVideo(f.rel_path);
                        else if (f.kind === "image") window.open(f.url, "_blank");
                      }}
                      className="flex min-w-0 flex-1 items-center gap-2 text-left"
                    >
                      {f.kind === "video" ? (
                        <Film className="h-3.5 w-3.5 shrink-0 text-[#2EA8FF]" />
                      ) : f.kind === "audio" ? (
                        <FileAudio className="h-3.5 w-3.5 shrink-0 text-emerald-400" />
                      ) : f.kind === "image" ? (
                        <ImageIcon className="h-3.5 w-3.5 shrink-0 text-amber-400" />
                      ) : (
                        <FileText className="h-3.5 w-3.5 shrink-0 text-zinc-500" />
                      )}
                      <span className="truncate text-[11px] text-zinc-200">{f.rel_path}</span>
                    </button>
                    <span className="shrink-0 font-mono text-[9px] text-zinc-500">{fmtSize(f.size_bytes)}</span>
                    <a href={f.download_url} className="text-zinc-500 hover:text-[#2EA8FF]" title="Download">
                      <Download className="h-3 w-3" />
                    </a>
                  </div>
                );
              })}
            </div>
          </>
        )}

        {sub === "broll" && (
          <div className="space-y-2.5">
            <p className="text-[11px] text-zinc-400">Fetch free stock B-roll (Pexels / Pixabay / Wikimedia Commons).</p>
            <input
              value={brollQuery}
              onChange={(e) => setBrollQuery(e.target.value)}
              placeholder="e.g. Colombo skyline, parliament, economy..."
              className="w-full rounded-lg border border-white/10 bg-[#0D0D0F] px-2.5 py-2 text-xs text-white outline-none focus:border-[#2EA8FF]"
            />
            <button
              disabled={busy !== null || !brollQuery.trim()}
              onClick={() =>
                run("broll", async () => {
                  await api.searchBroll(projectId, { query: brollQuery.trim(), orientation: "landscape", max_results: 3 });
                  onNotify(`Downloading B-roll for "${brollQuery}"...`, "ok");
                })
              }
              className="flex w-full items-center justify-center gap-1.5 rounded-lg bg-[#2EA8FF] py-2 text-xs font-bold text-black hover:bg-[#52B8FF] disabled:opacity-50"
            >
              <Search className="h-3.5 w-3.5" /> Search &amp; Download B-Roll
            </button>
          </div>
        )}

        {sub === "tts" && (
          <div className="space-y-2.5">
            <p className="text-[11px] text-zinc-400">Free neural Sinhala, Tamil &amp; English voiceover (edge-tts).</p>
            <select
              value={ttsVoice}
              onChange={(e) => setTtsVoice(e.target.value)}
              className="w-full rounded-lg border border-white/10 bg-[#0D0D0F] px-2.5 py-1.5 text-xs text-white outline-none"
            >
              <option value="si_female">Sinhala Female (Thilini)</option>
              <option value="si_male">Sinhala Male (Sameera)</option>
              <option value="ta_female">Tamil Female (Saranya)</option>
              <option value="ta_male">Tamil Male (Kumar)</option>
              <option value="en_female">English Female</option>
              <option value="en_male">English Male</option>
            </select>
            <textarea
              rows={4}
              value={ttsText}
              onChange={(e) => setTtsText(e.target.value)}
              placeholder="සිංහල, தமிழ் හෝ English voiceover text මෙතන type කරන්න..."
              className="w-full rounded-lg border border-white/10 bg-[#0D0D0F] p-2.5 text-xs text-white outline-none focus:border-[#2EA8FF]"
            />
            <button
              disabled={busy !== null || !ttsText.trim()}
              onClick={() =>
                run("tts", async () => {
                  await api.generateTts(projectId, {
                    text: ttsText.trim(),
                    voice: ttsVoice,
                    rate: "+0%",
                    filename: `tts_${ttsVoice}.mp3`,
                  });
                  onNotify("Neural voiceover generation started.", "ok");
                })
              }
              className="flex w-full items-center justify-center gap-1.5 rounded-lg bg-[#2EA8FF] py-2 text-xs font-bold text-black hover:bg-[#52B8FF] disabled:opacity-50"
            >
              <Mic className="h-3.5 w-3.5" /> Generate Voiceover MP3
            </button>
          </div>
        )}

        {sub === "jobs" && (
          <div className="space-y-1.5">
            {jobs.length === 0 ? (
              <p className="py-4 text-center text-[11px] text-zinc-500">No background jobs yet.</p>
            ) : (
              jobs.slice(0, 15).map((j) => (
                <div
                  key={j.job_id}
                  className="flex items-center justify-between rounded-lg border border-white/[0.06] bg-[#0D0D0F] px-2.5 py-1.5 text-[11px]"
                >
                  <div className="min-w-0">
                    <div className="truncate font-medium text-zinc-200">{j.tool_name}</div>
                    {j.error && <div className="truncate text-[10px] text-rose-400">{j.error}</div>}
                  </div>
                  <div className="ml-2 flex shrink-0 items-center gap-1.5">
                    <span
                      className={`rounded px-1.5 py-0.5 font-mono text-[9px] font-semibold ${
                        j.status === "completed"
                          ? "bg-emerald-500/15 text-emerald-300"
                          : j.status === "running"
                          ? "bg-amber-500/15 text-amber-300"
                          : "bg-rose-500/15 text-rose-300"
                      }`}
                    >
                      {j.status} · {j.elapsed_s}s
                    </span>
                    {j.status === "running" && (
                      <button
                        onClick={() =>
                          run(`cancel_${j.job_id}`, async () => {
                            await api.cancelJob(j.job_id);
                            onNotify(`Cancelled job ${j.tool_name}.`, "ok");
                          })
                        }
                        className="rounded bg-rose-500/20 px-1.5 py-0.5 text-[9px] font-semibold text-rose-300 hover:bg-rose-500/35"
                        title="Cancel running job"
                      >
                        Cancel
                      </button>
                    )}
                  </div>
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </div>
  );
}
