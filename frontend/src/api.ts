import type {
  BrandKit,
  DoctorInfo,
  FrameNote,
  JobSummary,
  LutItem,
  MotionTemplate,
  OverlayItem,
  Project,
  ProjectDetailResponse,
  ProjectManifest,
  QCReport,
  StudioSettings,
  TweaksStore,
  VersionSummary,
} from "./types";

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    credentials: "include",
    cache: "no-store",
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    let msg = `HTTP ${res.status}`;
    try {
      const data = await res.json();
      msg = data.detail || data.error || msg;
    } catch {
      msg = (await res.text()) || msg;
    }
    throw new Error(msg);
  }
  return res.json() as Promise<T>;
}

export const api = {
  authStatus: () => req<{ auth_enabled: boolean; authenticated: boolean }>("/api/auth/status"),
  login: (password: string) => req<{ ok: boolean }>("/api/auth/login", { method: "POST", body: JSON.stringify({ password }) }),
  logout: () => req<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),

  doctor: () => req<DoctorInfo>("/api/doctor"),
  fonts: () => req<{ custom_fonts: Array<{ filename: string; family: string }> }>("/api/fonts"),
  uploadFont: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<{ ok: boolean; fonts: { custom_fonts: Array<{ filename: string; family: string }> } }>("/api/fonts/upload", {
      method: "POST",
      body: fd,
    });
  },
  convertFm: (text: string, font_filename?: string) =>
    req<{ ok: boolean; fm_encoded_pure: string; fm_html_mixed: string; font_filename: string | null }>("/api/fonts/convert-fm", {
      method: "POST",
      body: JSON.stringify({ text, font_filename }),
    }),
  getSettings: () => req<{ ok: boolean; settings: StudioSettings }>("/api/settings"),
  saveSettings: (payload: Partial<StudioSettings>) =>
    req<{ ok: boolean; settings: StudioSettings }>("/api/settings", { method: "PUT", body: JSON.stringify(payload) }),

  listProjects: () =>
    req<{ ok: boolean; projects: Project[]; discoverable_folders: Array<{ folder: string; source_file: string; host_path: string }> }>(
      "/api/projects"
    ),
  importFolder: (folder: string) =>
    req<{ ok: boolean; project: Project }>("/api/projects/import-folder", { method: "POST", body: JSON.stringify({ folder }) }),
  uploadProject: (file: File, name: string) => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("name", name);
    return req<{ ok: boolean; project: Project }>("/api/projects/upload", { method: "POST", body: fd });
  },
  downloadProject: (url: string, name: string) =>
    req<{ ok: boolean; project: Project; job: JobSummary }>("/api/projects/download", {
      method: "POST",
      body: JSON.stringify({ url, name }),
    }),
  createMotionProject: (payload: { name: string; aspect: string; duration_s: number; bg_color?: string; template_id?: string }) =>
    req<{ ok: boolean; project: Project }>("/api/projects/create-motion", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getProject: (id: string) => req<ProjectDetailResponse>(`/api/projects/${id}`),
  deleteProject: (id: string, deleteFiles = false) =>
    req<{ ok: boolean }>(`/api/projects/${id}?delete_files=${deleteFiles}`, { method: "DELETE" }),

  probeProject: (id: string, target_file?: string) =>
    req<{ ok: boolean; probe: any }>(`/api/projects/${id}/probe`, { method: "POST", body: JSON.stringify({ target_file }) }),
  inspectProject: (id: string, payload: { target_file?: string; contact_sheet?: boolean; extract_audio_chunks?: boolean }) =>
    req<{ ok: boolean; job: JobSummary }>(`/api/projects/${id}/inspect`, { method: "POST", body: JSON.stringify(payload) }),
  findHighlights: (id: string, payload: { target_file?: string; language: string; model: string; window_s: number; top_k: number }) =>
    req<{ ok: boolean; job: JobSummary }>(`/api/projects/${id}/highlights`, { method: "POST", body: JSON.stringify(payload) }),
  extractClips: (id: string, payload: { target_file?: string; clips: any[]; accurate_trim: boolean; auto_polish_vertical: boolean; ignore_corner_pip: boolean }) =>
    req<{ ok: boolean; job: JobSummary }>(`/api/projects/${id}/extract-clips`, { method: "POST", body: JSON.stringify(payload) }),
  transcribe: (id: string, payload: { target_file?: string; model: string; language?: string }) =>
    req<{ ok: boolean; job: JobSummary }>(`/api/projects/${id}/transcribe`, { method: "POST", body: JSON.stringify(payload) }),
  cleanAudio: (id: string, payload: { target_file?: string; normalize_lufs: number; presence_eq: boolean }) =>
    req<{ ok: boolean; job: JobSummary }>(`/api/projects/${id}/clean-audio`, { method: "POST", body: JSON.stringify(payload) }),
  mixBgm: (id: string, musicFile: File, targetFile: string, musicDb: number, duckRatio: number) => {
    const fd = new FormData();
    fd.append("music_file", musicFile);
    fd.append("target_file", targetFile);
    fd.append("music_db", String(musicDb));
    fd.append("duck_ratio", String(duckRatio));
    return req<{ ok: boolean; job: JobSummary }>(`/api/projects/${id}/mix-bgm`, { method: "POST", body: fd });
  },
  smartReframe: (id: string, payload: { target_file?: string; target_aspect: string; ignore_corner_pip: boolean; wide_shot_mode: string }) =>
    req<{ ok: boolean; job: JobSummary }>(`/api/projects/${id}/smart-reframe`, { method: "POST", body: JSON.stringify(payload) }),
  autoCut: (id: string, payload: { target_file?: string; min_silence_ms: number; punch_in_scale: number; ignore_corner_pip: boolean; render: boolean }) =>
    req<{ ok: boolean; job: JobSummary }>(`/api/projects/${id}/auto-cut`, { method: "POST", body: JSON.stringify(payload) }),
  generateTts: (id: string, payload: { text: string; voice: string; rate: string; filename: string }) =>
    req<{ ok: boolean; job: JobSummary }>(`/api/projects/${id}/tts`, { method: "POST", body: JSON.stringify(payload) }),
  searchBroll: (id: string, payload: { query: string; orientation: string; max_results: number }) =>
    req<{ ok: boolean; job: JobSummary }>(`/api/projects/${id}/broll`, { method: "POST", body: JSON.stringify(payload) }),

  buildCaptions: (id: string, payload: any) =>
    req<{ ok: boolean; ass_rel_path: string; ass_url: string; proof_rel_path: string | null; proof_url: string | null; result: any }>(
      `/api/projects/${id}/captions/build`,
      { method: "POST", body: JSON.stringify(payload) }
    ),
  autoWrapEnglish: (events: any[]) =>
    req<{ ok: boolean; events: any[] }>("/api/captions/auto-wrap", { method: "POST", body: JSON.stringify({ events }) }),
  aiCleanCaptions: (events: any[], language: string, wrap_en_for_fm: boolean) =>
    req<{ ok: boolean; changed: number; events: any[] }>("/api/copilot/clean-captions", {
      method: "POST",
      body: JSON.stringify({ events, language, wrap_en_for_fm }),
    }),
  aiPickHighlights: (candidates: any[], max_picks = 4) =>
    req<{ ok: boolean; picks: Array<{ rank: number; name: string; hook_title: string; reason: string; start: number; end: number }> }>(
      "/api/copilot/pick-highlights",
      { method: "POST", body: JSON.stringify({ candidates, max_picks }) }
    ),

  renderBroadcast: (id: string, payload: any) =>
    req<{ ok: boolean; job: JobSummary }>(`/api/projects/${id}/render/broadcast`, { method: "POST", body: JSON.stringify(payload) }),
  renderMaster: (id: string, payload: any) =>
    req<{ ok: boolean; job: JobSummary }>(`/api/projects/${id}/render/master`, { method: "POST", body: JSON.stringify(payload) }),
  qualityCheck: (id: string, target_file?: string) =>
    req<{ ok: boolean; qc: QCReport }>(`/api/projects/${id}/quality-check`, { method: "POST", body: JSON.stringify({ target_file }) }),
  exportOtio: (id: string, timeline_name: string) =>
    req<{ ok: boolean; download_url: string; result: any }>(`/api/projects/${id}/export-otio`, {
      method: "POST",
      body: JSON.stringify({ timeline_name }),
    }),

  // ==================== v2.0 STUDIO APIS ====================
  updateManifest: (id: string, patch: Partial<ProjectManifest>) =>
    req<{ ok: boolean; manifest: ProjectManifest }>(`/api/projects/${id}/manifest`, { method: "PUT", body: JSON.stringify(patch) }),
  getBrandKit: (id: string) => req<{ ok: boolean; brandkit: BrandKit }>(`/api/projects/${id}/brandkit`),
  saveBrandKit: (id: string, updates: Partial<BrandKit>) =>
    req<{ ok: boolean; brandkit: BrandKit }>(`/api/projects/${id}/brandkit`, { method: "PUT", body: JSON.stringify(updates) }),
  saveTweaks: (id: string, overlayId: string, elementTweaks: Record<string, any>) =>
    req<{ ok: boolean; tweaks: TweaksStore }>(`/api/projects/${id}/tweaks/${overlayId}`, {
      method: "PUT",
      body: JSON.stringify(elementTweaks),
    }),

  listNotes: (id: string, status = "all") => req<{ ok: boolean; notes: FrameNote[] }>(`/api/projects/${id}/notes?status=${status}`),
  addNote: (
    id: string,
    payload: { timestamp_s: number; note: string; bbox?: [number, number, number, number] | null; target_file?: string }
  ) => req<{ ok: boolean; note: FrameNote }>(`/api/projects/${id}/notes`, { method: "POST", body: JSON.stringify(payload) }),
  resolveNote: (id: string, noteId: string, payload: { resolution?: string; status: "resolved" | "open" | "deleted" }) =>
    req<{ ok: boolean; note?: FrameNote }>(`/api/projects/${id}/notes/${noteId}`, { method: "PATCH", body: JSON.stringify(payload) }),

  listVersions: (id: string) => req<{ ok: boolean; active_version: string | null; versions: VersionSummary[] }>(`/api/projects/${id}/versions`),
  versionAction: (id: string, payload: { action: "snapshot" | "restore"; label?: string; version_id?: string }) =>
    req<{ ok: boolean; version_id: string; label: string }>(`/api/projects/${id}/versions`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runTextCut: (
    id: string,
    payload: {
      target_file?: string;
      words: any[];
      deleted_word_ids: number[];
      trim_pauses_over_s?: number | null;
      alternate_punch_in?: boolean;
      punch_in_scale?: number;
      render?: boolean;
      output_name?: string;
    }
  ) => req<{ ok: boolean; cut: any; job: JobSummary | null }>(`/api/projects/${id}/textcut`, { method: "POST", body: JSON.stringify(payload) }),

  listTemplates: () => req<{ ok: boolean; count: number; templates: MotionTemplate[] }>("/api/templates"),
  applyOverlay: (
    id: string,
    payload: { template_id: string; params: Record<string, any>; start_s: number; duration_s?: number; label?: string; overlay_id?: string }
  ) => req<{ ok: boolean; overlay: OverlayItem }>(`/api/projects/${id}/overlays/apply`, { method: "POST", body: JSON.stringify(payload) }),
  deleteOverlay: (id: string, overlayId: string) =>
    req<{ ok: boolean; overlays: OverlayItem[] }>(`/api/projects/${id}/overlays/${overlayId}`, { method: "DELETE" }),
  proofOverlay: (id: string, overlayId: string, t = 1.2) =>
    req<{ ok: boolean; proof_url: string; result: any }>(`/api/projects/${id}/overlays/${overlayId}/proof`, {
      method: "POST",
      body: JSON.stringify({ t }),
    }),
  renderOverlay: (
    id: string,
    overlayId: string,
    payload: { target_file?: string; output_name?: string; full_canvas_mp4?: boolean; bg_color?: string; audio_file?: string }
  ) =>
    req<{ ok: boolean; job: JobSummary }>(`/api/projects/${id}/overlays/${overlayId}/render`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listLuts: () => req<{ ok: boolean; count: number; luts: LutItem[] }>("/api/luts"),
  uploadLut: (file: File) => {
    const fd = new FormData();
    fd.append("file", file);
    return req<{ ok: boolean; luts: LutItem[] }>("/api/luts/upload", { method: "POST", body: fd });
  },

  listJobs: (projectId?: string) =>
    req<{ ok: boolean; jobs: JobSummary[] }>(projectId ? `/api/jobs?project_id=${projectId}` : "/api/jobs"),
  getJob: (jobId: string) => req<JobSummary>(`/api/jobs/${jobId}`),
  cancelJob: (jobId: string) => req<{ ok: boolean; status: string }>(`/api/jobs/${jobId}/cancel`, { method: "POST" }),
};
