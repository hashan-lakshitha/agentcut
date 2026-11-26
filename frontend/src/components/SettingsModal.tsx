import { useEffect, useState } from "react";
import { CheckCircle2, KeyRound, RefreshCw, Save, Sparkles, X, XCircle } from "lucide-react";
import { api } from "../api";
import type { DoctorInfo, StudioSettings } from "../types";

interface Props {
  open: boolean;
  doctor: DoctorInfo | null;
  onClose: () => void;
  onRefreshDoctor: () => void;
  onNotify: (msg: string, kind?: "ok" | "err") => void;
}

export function SettingsModal({ open, doctor, onClose, onRefreshDoctor, onNotify }: Props) {
  const [settings, setSettings] = useState<StudioSettings | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    api
      .getSettings()
      .then((res) => setSettings(res.settings))
      .catch((e) => onNotify(e.message, "err"));
  }, [open]);

  if (!open) return null;

  const save = async () => {
    if (!settings) return;
    setSaving(true);
    try {
      const res = await api.saveSettings(settings);
      setSettings(res.settings);
      onNotify("Settings saved cleanly.", "ok");
    } catch (e: any) {
      onNotify(e.message, "err");
    } finally {
      setSaving(false);
    }
  };

  const capRow = (label: string, ok: boolean | undefined) => (
    <div className="flex items-center justify-between rounded-lg border border-slate-800 bg-[#0B0E14] px-3 py-2 text-xs">
      <span className="text-slate-300">{label}</span>
      {ok ? (
        <span className="flex items-center gap-1 font-medium text-emerald-400">
          <CheckCircle2 className="h-3.5 w-3.5" /> Ready
        </span>
      ) : (
        <span className="flex items-center gap-1 font-medium text-amber-400">
          <XCircle className="h-3.5 w-3.5" /> Off
        </span>
      )}
    </div>
  );

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4 backdrop-blur-sm">
      <div className="max-h-[90vh] w-full max-w-2xl overflow-y-auto rounded-2xl border border-slate-800 bg-[#131822] shadow-2xl">
        <div className="flex items-center justify-between border-b border-slate-800 px-5 py-4">
          <div className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-indigo-400" />
            <h2 className="text-base font-semibold text-white">Studio Settings & System Doctor</h2>
          </div>
          <button onClick={onClose} className="rounded-lg p-1 text-slate-400 hover:bg-slate-800 hover:text-white">
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="space-y-6 p-5">
          {/* Optional AI Co-Pilot */}
          {settings && (
            <section className="space-y-3">
              <div className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-violet-400" />
                <h3 className="text-sm font-semibold text-white">Optional AI Co-Pilot (Auto-Fix Captions & Pick Highlights)</h3>
              </div>
              <p className="text-xs text-slate-400">
                100% optional — all editing works offline without any API key. Add a Gemini or OpenAI/Ollama key to enable 1-click AI Sinhala proofreading and viral clip selection.
              </p>

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-300">Provider</label>
                  <select
                    value={settings.ai_provider}
                    onChange={(e) => setSettings({ ...settings, ai_provider: e.target.value })}
                    className="w-full rounded-lg border border-slate-700 bg-[#0B0E14] px-3 py-2 text-xs text-slate-100"
                  >
                    <option value="gemini">Google Gemini API</option>
                    <option value="openai">OpenAI / Compatible (Ollama / OpenRouter)</option>
                  </select>
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-300">Model</label>
                  <input
                    value={settings.ai_model}
                    onChange={(e) => setSettings({ ...settings, ai_model: e.target.value })}
                    placeholder="gemini-2.5-flash"
                    className="w-full rounded-lg border border-slate-700 bg-[#0B0E14] px-3 py-2 text-xs text-slate-100"
                  />
                </div>
                <div className="sm:col-span-2">
                  <label className="mb-1 block text-xs font-medium text-slate-300">
                    API Key {settings.ai_api_key_configured ? "(Configured)" : "(Not set)"}
                  </label>
                  <input
                    type="password"
                    value={settings.ai_api_key}
                    onChange={(e) => setSettings({ ...settings, ai_api_key: e.target.value })}
                    placeholder="Paste Gemini or OpenAI API key..."
                    className="w-full rounded-lg border border-slate-700 bg-[#0B0E14] px-3 py-2 text-xs text-slate-100"
                  />
                </div>
                {settings.ai_provider !== "gemini" && (
                  <div className="sm:col-span-2">
                    <label className="mb-1 block text-xs font-medium text-slate-300">Base URL (for OpenAI/Ollama)</label>
                    <input
                      value={settings.ai_base_url}
                      onChange={(e) => setSettings({ ...settings, ai_base_url: e.target.value })}
                      className="w-full rounded-lg border border-slate-700 bg-[#0B0E14] px-3 py-2 text-xs text-slate-100"
                    />
                  </div>
                )}
              </div>

              <div className="grid gap-3 pt-2 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-300">Pexels API Key (Optional B-Roll)</label>
                  <input
                    type="password"
                    value={settings.pexels_api_key}
                    onChange={(e) => setSettings({ ...settings, pexels_api_key: e.target.value })}
                    placeholder="Optional (Wikimedia keyless fallback active)"
                    className="w-full rounded-lg border border-slate-700 bg-[#0B0E14] px-3 py-2 text-xs text-slate-100"
                  />
                </div>
                <div>
                  <label className="mb-1 block text-xs font-medium text-slate-300">Pixabay API Key (Optional B-Roll)</label>
                  <input
                    type="password"
                    value={settings.pixabay_api_key}
                    onChange={(e) => setSettings({ ...settings, pixabay_api_key: e.target.value })}
                    placeholder="Optional"
                    className="w-full rounded-lg border border-slate-700 bg-[#0B0E14] px-3 py-2 text-xs text-slate-100"
                  />
                </div>
              </div>

              <div className="flex justify-end pt-1">
                <button
                  onClick={save}
                  disabled={saving}
                  className="flex items-center gap-1.5 rounded-lg bg-indigo-600 px-4 py-2 text-xs font-semibold text-white transition hover:bg-indigo-500 disabled:opacity-50"
                >
                  <Save className="h-3.5 w-3.5" />
                  {saving ? "Saving..." : "Save Settings"}
                </button>
              </div>
            </section>
          )}

          {/* System Doctor */}
          <section className="space-y-3 border-t border-slate-800 pt-5">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold text-white">System Doctor & Native Capabilities</h3>
              <button
                onClick={onRefreshDoctor}
                className="flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-xs text-slate-300 hover:bg-slate-800"
              >
                <RefreshCw className="h-3 w-3" /> Re-check
              </button>
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              {capRow("Native FFmpeg + OpenCV QC (Zero kinocut)", doctor?.native_qc_ready)}
              {capRow("NVIDIA NVENC Hardware Encode", doctor?.ffmpeg.h264_nvenc_active)}
              {capRow(`CUDA GPUs (${doctor?.ai_capabilities.cuda_device_count ?? 0})`, (doctor?.ai_capabilities.cuda_device_count ?? 0) > 0)}
              {capRow("Moratuwa SinhaSpeech CT2 (Offline Baked)", doctor?.ai_capabilities.sinhaspeech_ct2_ready)}
              {capRow("DeepFilterNet3 AI Denoiser", doctor?.ai_capabilities.deep_filter_ready)}
              {capRow("OpenCV YuNet Face Tracker (9:16)", doctor?.ai_capabilities.yunet_model_ready)}
              {capRow("Silero VAD Auto-Cut", doctor?.ai_capabilities.silero_vad_ready)}
              {capRow("FFmpeg libass + HarfBuzz (Sinhala/Tamil)", doctor?.ffmpeg.libass && doctor?.ffmpeg.libharfbuzz)}
            </div>
            <p className="text-[11px] text-slate-500">
              MCP Endpoint preserved at <code className="text-indigo-300">/mcp</code> · Health at <code className="text-indigo-300">/health</code>
            </p>
          </section>
        </div>
      </div>
    </div>
  );
}
