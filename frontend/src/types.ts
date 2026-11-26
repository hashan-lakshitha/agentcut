export interface Project {
  id: string;
  name: string;
  dir_path: string;
  host_dir_path: string;
  source_path: string | null;
  host_source_path: string | null;
  source_exists: boolean;
  source_url: string | null;
  duration_s: number | null;
  width: number | null;
  height: number | null;
  fps: number | null;
  status: string;
  metadata: Record<string, any>;
  created_at: string;
  updated_at: string;
}

export interface ProjectFile {
  name: string;
  rel_path: string;
  kind: "video" | "audio" | "image" | "subtitle" | "timeline" | "other";
  size_bytes: number;
  mtime: number;
  url: string;
  download_url: string;
  container_path: string;
  host_path: string;
}

export interface JobSummary {
  job_id: string;
  project_id?: string | null;
  tool_name: string;
  status: "running" | "completed" | "failed";
  started_at: string;
  finished_at?: string | null;
  elapsed_s: number;
  error?: string | null;
  result?: any;
}

export interface HighlightCandidate {
  rank: number;
  start: number;
  end: number;
  duration_s: number;
  time_range: string;
  score: number;
  energy_score: number;
  spike_score: number;
  pace_score: number;
  heatmap_score: number;
  scene_cuts_inside: number;
  reasons: string[];
  excerpt: string;
}

export interface CaptionEvent {
  start: number;
  end: number;
  style: "Main" | "Highlight" | "Badge" | "Hook";
  text: string;
  words?: Array<{ word: string; start: number; end: number }>;
}

export interface CaptionDraft {
  project_id: string;
  engine: "fm" | "unicode";
  mode: "phrase" | "karaoke";
  language: "si" | "ta" | "en";
  preset: "broadcast_16_9" | "reel_9_16";
  font_file: string;
  events: CaptionEvent[];
  last_ass_path?: string | null;
  last_proof_path?: string | null;
  updated_at?: string;
}

export interface QCCheck {
  name: string;
  status: "pass" | "warn" | "fail";
  value: string | number;
  target: string;
  message: string;
}

export interface QCReport {
  engine: string;
  overall_score: number;
  all_passed: boolean;
  checks: QCCheck[];
  recommendations: string[];
  av_sync: {
    video_duration_s: number | null;
    audio_duration_s: number | null;
    video_frames: number | null;
    av_diff_s: number | null;
  };
}

export interface DoctorInfo {
  version: string;
  product: string;
  studio_ui_ready: boolean;
  native_qc_ready: boolean;
  ffmpeg: {
    version: string | null;
    libass: boolean;
    libharfbuzz: boolean;
    h264_nvenc_active: boolean;
  };
  ai_capabilities: {
    deep_filter_ready: boolean;
    yunet_model_ready: boolean;
    silero_vad_ready: boolean;
    sinhaspeech_ct2_ready: boolean;
    batched_whisper_ready: boolean;
    html_motion_engine_ready?: boolean;
    motion_templates_count?: number;
    luts_count?: number;
    cuda_device_count: number;
  };
  fonts_summary?: {
    custom_fonts: Array<{ filename: string; family: string }>;
  };
}

export interface StudioSettings {
  ai_provider: string;
  ai_api_key: string;
  ai_api_key_configured?: boolean;
  ai_model: string;
  ai_base_url: string;
  pexels_api_key: string;
  pexels_api_key_configured?: boolean;
  pixabay_api_key: string;
  pixabay_api_key_configured?: boolean;
  default_whisper_model: string;
  default_encoder: string;
}

export interface ColorGradeConfig {
  preset: string;
  lut_name: string;
  lut_intensity: number;
  exposure: number;
  contrast: number;
  saturation: number;
  warmth: number;
  gamma: number;
  vignette: number;
}

export interface OverlayItem {
  id: string;
  template_id: string;
  label: string;
  html_rel: string;
  motion_md_rel?: string;
  start_s: number;
  duration_s: number;
  end_s: number;
  enabled: boolean;
  params: Record<string, any>;
}

export interface OverlayElementInfo {
  id: string;
  label: string;
  text: string;
  editable_text: boolean;
  color: string;
  font_size: number;
  rect: { x: number; y: number; w: number; h: number; px_x: number; px_y: number; px_w: number; px_h: number };
}

export interface BrandKit {
  name: string;
  channel_name: string;
  handle: string;
  colors: {
    primary: string;
    accent: string;
    surface: string;
    surface_alpha?: number;
    text: string;
    muted: string;
    danger: string;
  };
  fonts: {
    sinhala: string;
    sinhala_fm: string;
    sinhala_font_mode?: "fm" | "unicode";
    tamil: string;
    english: string;
    mono: string;
  };
  safe_zones: {
    pip_spare_bottom_right: boolean;
    reel_bottom_margin_px: number;
    broadcast_bottom_margin_px: number;
  };
  logo_rel_path?: string | null;
}

export interface ProjectManifest {
  schema_version: string;
  active_cutlist_rel: string | null;
  overlays: OverlayItem[];
  color_grade: ColorGradeConfig;
  textcut: {
    deleted_word_ids: number[];
    trim_pauses_over_s: number | null;
  };
  active_version: string | null;
  updated_at?: string;
}

export interface TweaksStore {
  overlays: Record<string, Record<string, Record<string, any>>>;
  updated_at?: string | null;
}

export interface FrameNote {
  id: string;
  timestamp_s: number;
  end_timestamp_s?: number | null;
  note: string;
  bbox?: [number, number, number, number] | null;
  author: string;
  status: "open" | "resolved";
  resolution: string;
  frame_rel_path?: string | null;
  crop_rel_path?: string | null;
  created_at: string;
  resolved_at?: string | null;
}

export interface VersionSummary {
  version_id: string;
  label: string;
  created_at: string;
  restored_from?: string | null;
  overlay_count: number;
  open_notes: number;
}

export interface TranscriptWord {
  id: number;
  seg_idx: number;
  word: string;
  start: number;
  end: number;
  deleted: boolean;
  retake_candidate: boolean;
}

export interface TranscriptPause {
  after_word_id: number;
  start: number;
  end: number;
  duration_s: number;
}

export interface TranscriptDocument {
  ok: boolean;
  language?: string | null;
  model?: string | null;
  word_count: number;
  pause_count: number;
  retake_word_ids: number[];
  duration_s: number;
  words: TranscriptWord[];
  pauses: TranscriptPause[];
}

export interface MotionTemplate {
  id: string;
  name: string;
  category: string;
  description: string;
  supported_aspects: string[];
  default_duration_s: number;
  slots: Record<string, string>;
}

export interface LutItem {
  filename: string;
  title: string;
  builtin: boolean;
  host_path?: string;
}

export interface ProjectDetailResponse {
  ok: boolean;
  project: Project;
  files: ProjectFile[];
  caption_draft: CaptionDraft | null;
  highlights: { candidates?: HighlightCandidate[]; duration_s?: number; model?: string; device?: string } | null;
  transcript: { segments?: Array<{ start: number; end: number; text: string; words?: any[] }>; language?: string; model?: string } | null;
  transcript_doc?: TranscriptDocument | null;
  manifest?: ProjectManifest;
  brandkit?: BrandKit;
  tweaks?: TweaksStore;
  notes?: FrameNote[];
  versions?: VersionSummary[];
  jobs: JobSummary[];
}
