import { useRef, useState } from "react";
import { Crop, Mic, Music, Scissors, Sparkles } from "lucide-react";
import { api } from "../../../api";

interface Props {
  projectId: string;
  activeVideoRel: string;
  onRefresh: () => Promise<void>;
  onNotify: (msg: string, kind?: "ok" | "err") => void;
}

export function EnhancePanel({ projectId, activeVideoRel, onRefresh, onNotify }: Props) {
  const [aspect, setAspect] = useState("9:16");
  const [ignorePip, setIgnorePip] = useState(true);
  const [wideShotMode, setWideShotMode] = useState("center");
  const [bgmDb, setBgmDb] = useState(-16);
  const [busy, setBusy] = useState<string | null>(null);
  const bgmRef = useRef<HTMLInputElement | null>(null);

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
      <div className="flex h-10 shrink-0 items-center border-b border-white/[0.06] px-3">
        <span className="flex items-center gap-1.5 text-xs font-semibold text-zinc-200">
          <Sparkles className="h-3.5 w-3.5 text-[#2EA8FF]" /> Audio AI &amp; Smart Frame
        </span>
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto p-3 text-xs">
        {/* 1. DeepFilterNet3 AI Denoiser */}
        <div className="space-y-2 rounded-xl border border-white/[0.07] bg-[#0D0D0F] p-3">
          <div className="flex items-center gap-1.5 font-semibold text-zinc-100">
            <Mic className="h-3.5 w-3.5 text-emerald-400" /> DeepFilterNet3 Voice Cleanup
          </div>
          <p className="text-[11px] text-zinc-400">
            Removes crowd/rally/PA noise + masters to -14 LUFS (lossless video copy).
          </p>
          <button
            disabled={busy !== null}
            onClick={() =>
              run("clean", async () => {
                await api.cleanAudio(projectId, {
                  target_file: activeVideoRel || undefined,
                  normalize_lufs: -14.0,
                  presence_eq: true,
                });
                onNotify("DeepFilterNet3 audio cleanup started.", "ok");
              })
            }
            className="w-full rounded-lg bg-emerald-600 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500 disabled:opacity-50"
          >
            Clean Audio (-14 LUFS)
          </button>
        </div>

        {/* 2. YuNet Neural Face-Tracked Smart Reframe */}
        <div className="space-y-2 rounded-xl border border-white/[0.07] bg-[#0D0D0F] p-3">
          <div className="flex items-center gap-1.5 font-semibold text-zinc-100">
            <Crop className="h-3.5 w-3.5 text-[#2EA8FF]" /> YuNet Face-Tracked Reframe
          </div>
          <div className="grid grid-cols-2 gap-2">
            <select
              value={aspect}
              onChange={(e) => setAspect(e.target.value)}
              className="rounded-md border border-white/10 bg-[#141416] px-2 py-1 text-[11px] text-white"
            >
              <option value="9:16">9:16 Reel / Short</option>
              <option value="1:1">1:1 Square</option>
              <option value="4:5">4:5 Feed</option>
            </select>
            <select
              value={wideShotMode}
              onChange={(e) => setWideShotMode(e.target.value)}
              className="rounded-md border border-white/10 bg-[#141416] px-2 py-1 text-[11px] text-white"
            >
              <option value="center">Wide: Center</option>
              <option value="blur_bg">Wide: Blur BG</option>
            </select>
          </div>
          <label className="flex items-center gap-2 text-[11px] text-zinc-300">
            <input type="checkbox" checked={ignorePip} onChange={(e) => setIgnorePip(e.target.checked)} />
            Ignore corner Sign-Language PiP
          </label>
          <button
            disabled={busy !== null}
            onClick={() =>
              run("reframe", async () => {
                await api.smartReframe(projectId, {
                  target_file: activeVideoRel || undefined,
                  target_aspect: aspect,
                  ignore_corner_pip: ignorePip,
                  wide_shot_mode: wideShotMode,
                });
                onNotify(`YuNet ${aspect} smart reframing started.`, "ok");
              })
            }
            className="w-full rounded-lg bg-[#2EA8FF] py-1.5 text-xs font-bold text-black hover:bg-[#52B8FF] disabled:opacity-50"
          >
            Smart Reframe ({aspect})
          </button>
        </div>

        {/* 3. Silero VAD Auto-Jumpcut */}
        <div className="space-y-2 rounded-xl border border-white/[0.07] bg-[#0D0D0F] p-3">
          <div className="flex items-center gap-1.5 font-semibold text-zinc-100">
            <Scissors className="h-3.5 w-3.5 text-amber-400" /> Silero VAD Auto-Cut
          </div>
          <p className="text-[11px] text-zinc-400">
            Auto-removes dead air with eye-line-locked normal ↔ 1.13x punch-in cuts.
          </p>
          <button
            disabled={busy !== null}
            onClick={() =>
              run("autocut", async () => {
                await api.autoCut(projectId, {
                  target_file: activeVideoRel || undefined,
                  min_silence_ms: 550,
                  punch_in_scale: 1.13,
                  ignore_corner_pip: ignorePip,
                  render: true,
                });
                onNotify("Silero VAD talking-head auto-cut started.", "ok");
              })
            }
            className="w-full rounded-lg border border-white/10 bg-[#1B1B1E] py-1.5 text-xs font-semibold text-zinc-100 hover:bg-zinc-800"
          >
            Auto-Cut Silences &amp; Render
          </button>
        </div>

        {/* 4. Sidechain BGM Auto-Ducking */}
        <div className="space-y-2 rounded-xl border border-white/[0.07] bg-[#0D0D0F] p-3">
          <div className="flex items-center justify-between">
            <span className="flex items-center gap-1.5 font-semibold text-zinc-100">
              <Music className="h-3.5 w-3.5 text-fuchsia-400" /> Sidechain BGM Duck
            </span>
            <span className="font-mono text-[10px] text-[#2EA8FF]">{bgmDb} dB</span>
          </div>
          <input
            type="range"
            min="-28"
            max="-6"
            value={bgmDb}
            onChange={(e) => setBgmDb(Number(e.target.value))}
            className="w-full"
          />
          <input
            ref={bgmRef}
            type="file"
            accept="audio/*"
            className="hidden"
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (!f) return;
              run("bgm", async () => {
                await api.mixBgm(projectId, f, activeVideoRel || "source.mp4", bgmDb, 6.0);
                onNotify(`Mixing "${f.name}" with sidechain ducking.`, "ok");
              });
            }}
          />
          <button
            disabled={busy !== null}
            onClick={() => bgmRef.current?.click()}
            className="w-full rounded-lg border border-white/10 bg-[#1B1B1E] py-1.5 text-xs font-semibold text-zinc-200 hover:bg-zinc-800"
          >
            Upload Music &amp; Auto-Duck
          </button>
        </div>
      </div>
    </div>
  );
}
