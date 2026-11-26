import { useState } from "react";
import { CheckCircle2, History, MessageSquare, RotateCcw, Save, Trash2 } from "lucide-react";
import { api } from "../../../api";
import type { FrameNote, VersionSummary } from "../../../types";

interface Props {
  projectId: string;
  notes: FrameNote[];
  versions: VersionSummary[];
  activeVersion?: string | null;
  onSeek: (sec: number) => void;
  onRefresh: () => Promise<void>;
  onNotify: (msg: string, kind?: "ok" | "err") => void;
}

export function NotesVersionsPanel({ projectId, notes, versions, activeVersion, onSeek, onRefresh, onNotify }: Props) {
  const [sub, setSub] = useState<"notes" | "versions">("notes");
  const [snapLabel, setSnapLabel] = useState("");
  const [busy, setBusy] = useState(false);

  return (
    <div className="flex h-full flex-col overflow-hidden">
      <div className="flex h-10 shrink-0 items-center justify-between border-b border-white/[0.06] px-3">
        <span className="text-xs font-semibold text-zinc-200">AI Notes &amp; History</span>
        <div className="flex gap-1">
          <button
            onClick={() => setSub("notes")}
            className={`rounded-md px-2 py-0.5 text-[10px] font-medium ${
              sub === "notes" ? "bg-[#2EA8FF]/20 text-[#2EA8FF]" : "text-zinc-500 hover:text-zinc-200"
            }`}
          >
            Notes ({notes.length})
          </button>
          <button
            onClick={() => setSub("versions")}
            className={`rounded-md px-2 py-0.5 text-[10px] font-medium ${
              sub === "versions" ? "bg-[#2EA8FF]/20 text-[#2EA8FF]" : "text-zinc-500 hover:text-zinc-200"
            }`}
          >
            Versions ({versions.length})
          </button>
        </div>
      </div>

      <div className="flex-1 space-y-2.5 overflow-y-auto p-3 text-xs">
        {sub === "notes" ? (
          <>
            <p className="text-[10px] text-zinc-500">
              Press <kbd className="rounded bg-white/10 px-1 text-amber-300">N</kbd> to box any spot on the canvas.
              Antigravity reads close-up crops via <code className="text-[#2EA8FF]">video_notes_list</code>.
            </p>
            {notes.length === 0 ? (
              <div className="flex flex-col items-center gap-1.5 rounded-xl border border-dashed border-white/10 p-5 text-center text-[11px] text-zinc-500">
                <MessageSquare className="h-5 w-5 opacity-50" />
                <span>No frame notes pinned yet.</span>
              </div>
            ) : (
              notes.map((n) => (
                <div key={n.id} className="rounded-xl border border-white/[0.07] bg-[#0D0D0F] p-2.5">
                  <div className="flex items-center justify-between">
                    <button
                      onClick={() => onSeek(n.timestamp_s)}
                      className="rounded bg-amber-500/15 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-amber-300"
                    >
                      @{n.timestamp_s.toFixed(2)}s
                    </button>
                    <div className="flex items-center gap-1">
                      <button
                        onClick={async () => {
                          await api.resolveNote(projectId, n.id, {
                            status: n.status === "open" ? "resolved" : "open",
                            resolution: n.status === "open" ? "Resolved in Studio" : "",
                          });
                          await onRefresh();
                        }}
                        className={`rounded px-1.5 py-0.5 text-[9px] font-semibold ${
                          n.status === "open" ? "bg-emerald-500/15 text-emerald-300" : "bg-white/5 text-zinc-500"
                        }`}
                      >
                        <CheckCircle2 className="inline h-2.5 w-2.5" /> {n.status === "open" ? "Resolve" : "Reopen"}
                      </button>
                      <button
                        onClick={async () => {
                          await api.resolveNote(projectId, n.id, { status: "deleted" });
                          await onRefresh();
                        }}
                        className="p-0.5 text-zinc-500 hover:text-rose-400"
                      >
                        <Trash2 className="h-3 w-3" />
                      </button>
                    </div>
                  </div>
                  <p className="mt-1.5 text-[11px] text-zinc-200">{n.note}</p>
                  {n.crop_rel_path && (
                    <a
                      href={`/api/media/${projectId}/${n.crop_rel_path}`}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-2 block"
                    >
                      <img
                        src={`/api/media/${projectId}/${n.crop_rel_path}`}
                        alt="Close-up crop"
                        className="h-16 rounded border border-amber-400/35 object-cover"
                      />
                    </a>
                  )}
                </div>
              ))
            )}
          </>
        ) : (
          <>
            <div className="flex gap-1.5">
              <input
                value={snapLabel}
                onChange={(e) => setSnapLabel(e.target.value)}
                placeholder="Snapshot label..."
                className="flex-1 rounded-lg border border-white/10 bg-[#0D0D0F] px-2.5 py-1.5 text-xs text-white outline-none"
              />
              <button
                disabled={busy}
                onClick={async () => {
                  setBusy(true);
                  try {
                    const r = await api.versionAction(projectId, {
                      action: "snapshot",
                      label: snapLabel.trim() || undefined,
                    });
                    setSnapLabel("");
                    onNotify(`Saved immutable snapshot ${r.version_id}.`, "ok");
                    await onRefresh();
                  } finally {
                    setBusy(false);
                  }
                }}
                className="flex items-center gap-1 rounded-lg bg-[#2EA8FF] px-2.5 py-1.5 text-[11px] font-bold text-black hover:bg-[#52B8FF]"
              >
                <Save className="h-3 w-3" /> Save
              </button>
            </div>

            {versions.length === 0 ? (
              <div className="flex flex-col items-center gap-1.5 rounded-xl border border-dashed border-white/10 p-5 text-center text-[11px] text-zinc-500">
                <History className="h-5 w-5 opacity-50" />
                <span>No snapshots saved yet.</span>
              </div>
            ) : (
              versions.map((v) => (
                <div
                  key={v.version_id}
                  className="flex items-center justify-between rounded-lg border border-white/[0.07] bg-[#0D0D0F] px-2.5 py-2"
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-1.5">
                      <span className="font-mono text-[11px] font-bold text-[#2EA8FF]">{v.version_id}</span>
                      <span className="truncate text-[11px] text-zinc-200">{v.label}</span>
                      {activeVersion === v.version_id && (
                        <span className="rounded bg-emerald-500/20 px-1 text-[8px] font-bold text-emerald-300">
                          ACTIVE
                        </span>
                      )}
                    </div>
                  </div>
                  <button
                    disabled={busy}
                    onClick={async () => {
                      if (!confirm(`Restore ${v.version_id}? (Non-destructive)`)) return;
                      setBusy(true);
                      try {
                        const r = await api.versionAction(projectId, { action: "restore", version_id: v.version_id });
                        onNotify(`Restored ${v.version_id} as ${r.version_id}.`, "ok");
                        await onRefresh();
                      } finally {
                        setBusy(false);
                      }
                    }}
                    className="ml-2 flex shrink-0 items-center gap-1 rounded border border-white/10 bg-[#1B1B1E] px-2 py-1 text-[10px] text-zinc-300 hover:text-white"
                  >
                    <RotateCcw className="h-2.5 w-2.5" /> Restore
                  </button>
                </div>
              ))
            )}
          </>
        )}
      </div>
    </div>
  );
}
