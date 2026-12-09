export type WorkflowType = "repurpose";
export type ProjectStatus = "draft" | "processing" | "ready" | "failed" | "archived";

export interface User {
  id: string;
  email: string;
  display_name: string | null;
  locale: string;
  account_status: string;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
}

export interface Workspace {
  id: string;
  owner_user_id: string;
  name: string;
  created_at: string;
}

export interface Project {
  id: string;
  workspace_id: string;
  workflow_type: WorkflowType;
  title: string;
  description: string | null;
  status: ProjectStatus;
  brand_kit_id: string | null;
  settings: Record<string, unknown>;
  created_at: string;
  updated_at: string;
  archived_at: string | null;
}

export interface Asset {
  id: string;
  workspace_id: string;
  project_id: string | null;
  asset_type: string;
  status: "pending" | "uploaded" | "ready" | "rejected";
  original_filename: string;
  mime_type: string;
  size_bytes: number;
  duration_ms: number | null;
  width: number | null;
  height: number | null;
  fps: number | null;
  audio_streams: number | null;
  warnings: { code: string; message: string }[];
  failure_code: string | null;
  failure_message: string | null;
  created_at: string;
}

export interface UploadTarget {
  part_number: number;
  method: string;
  url: string;
}

export interface UploadPlan {
  asset_id: string;
  upload_id: string;
  upload_mode: "direct" | "multipart";
  part_size_bytes: number;
  total_parts: number;
  parts: UploadTarget[];
  presigned_put_url: string | null;
  expires_at: string;
}

export type JobStatus = "queued" | "running" | "succeeded" | "failed" | "cancelled";

export interface Job {
  id: string;
  workspace_id: string;
  project_id: string | null;
  task_type: string;
  status: JobStatus;
  progress: number;
  progress_message: string | null;
  attempts: number;
  max_attempts: number;
  result: Record<string, unknown>;
  error_code: string | null;
  user_safe_error_message: string | null;
  created_at: string;
}

export interface JobProgress {
  job_id: string;
  task_type: string;
  status: JobStatus;
  progress: number;
  message: string | null;
  error_code: string | null;
  error_message: string | null;
}

export interface Word {
  id: string;
  word_index: number;
  start_ms: number;
  end_ms: number;
  word: string;
  confidence: number | null;
}

export interface Segment {
  id: string;
  segment_index: number;
  speaker_id: string | null;
  start_ms: number;
  end_ms: number;
  text: string;
  original_text: string;
  is_edited: boolean;
  confidence: number | null;
  words: Word[];
}

export interface Transcript {
  id: string;
  project_id: string;
  asset_id: string | null;
  language: string;
  provider: string;
  model_name: string;
  duration_ms: number | null;
  status: string;
  version: number;
  word_count: number;
  created_at: string;
  segments: Segment[];
}

export interface ClipCandidate {
  id: string;
  project_id: string;
  transcript_id: string | null;
  start_ms: number;
  end_ms: number;
  duration_ms: number;
  title: string;
  hook: string;
  description: string;
  clip_type: string;
  editorial_score: number;
  explanation: string;
  transcript_snapshot: string;
  edited_transcript: string | null;
  speaker_ids: string[];
  suggested_graphics: Record<string, unknown>[];
  warnings: { code: string; message: string }[];
  status: "proposed" | "accepted" | "rejected";
  is_manual: boolean;
  prompt_version: string | null;
  llm_provider: string | null;
  llm_model: string | null;
  crop_mode: "center" | "manual" | "face_follow";
  crop_offset: number;
  preview_status: "none" | "rendering" | "ready" | "failed";
  preview_width: number | null;
  preview_height: number | null;
  preview_error: string | null;
  preview_rendered_at: string | null;
  reframe: Record<string, unknown>;
  motion_preset: string;
  captions_enabled: boolean;
  edit: ClipEdit;
  created_at: string;
}
export interface BrandKit {
  id: string;
  workspace_id: string;
  name: string;
  colors_json: Record<string, string>;
  font_config: Record<string, unknown>;
  caption_config: Record<string, unknown>;
  motion_preset: string;
  cta_style: string;
  glossary: string[];
  is_default: boolean;
  created_at: string;
  updated_at: string;
}

export interface AssetAccess {
  url: string;
  expires_at: string;
}
export interface MotionPreset {
  id: string;
  name: string;
  font: string;
  font_size: number;
  bold: boolean;
  uppercase: boolean;
  primary: string;
  accent: string;
  outline: number;
  animation: string;
}
export interface ExportRecord {
  id: string;
  project_id: string | null;
  clip_id: string | null;
  title: string;
  width: number;
  height: number;
  duration_ms: number;
  codec: string;
  file_size: number;
  status: string;
  motion_preset: string | null;
  created_at: string;
}
export interface UsageEntry {
  id: string;
  operation: string;
  status: string;
  reserved: number;
  charged: number;
  project_id: string | null;
  job_id: string | null;
  created_at: string | null;
}

export interface UsageSummary {
  balance: number;
  available: number;
  reserved: number;
  charged_total: number;
  by_operation: Record<string, number>;
  recent: UsageEntry[];
}
export interface ExportQueueItem {
  clip_id: string;
  title: string;
  start_ms: number;
  end_ms: number;
  duration_ms: number;
  state: "idle" | "rendering" | "ready" | "failed";
  progress: number;
  job_id: string | null;
  error: string | null;
  export_id: string | null;
  export_size: number;
}
export type EditPace = "off" | "natural" | "tight";

export interface EditSettings {
  pace: EditPace;
  remove_fillers: boolean;
  zooms: boolean;
}

export type CaptionPosition = "auto" | "top" | "middle" | "bottom";
export type CaptionAnimation = "pop" | "karaoke" | "fade";
export type CaptionHighlight = "box" | "color" | "none";
export type CaptionFont = "black" | "impact" | "clean" | "serif" | "mono";
export type CaptionSize = "s" | "m" | "l";

/** Вид субтитров и плашек клипа. null — как в выбранном стиле (пресете). */
export interface CaptionLook {
  style: CaptionAnimation | null;
  highlight: CaptionHighlight | null;
  text_color: string | null;
  accent_color: string | null;
  font: CaptionFont | null;
  size: CaptionSize;
  uppercase: boolean | null;
  position: CaptionPosition;
  callouts: boolean;
  hook: boolean;
}

export interface ClipEdit {
  settings: EditSettings;
  look?: CaptionLook;
  /** Итог последнего монтажа: сколько вырезано и сколько склеек. */
  last: {
    source_ms?: number;
    duration_ms?: number;
    removed_ms?: number;
    cuts?: number;
    fillers_removed?: number;
    callouts?: number;
    graphics?: string;
    layout?: { caption_y: number; callout_y: number; faces: number[][]; position: string } | null;
  };
  moments: number;
}

export interface PreviewOptions {
  crop_mode?: string;
  crop_offset?: number;
  motion_preset?: string;
  captions?: boolean;
  pace?: EditPace;
  remove_fillers?: boolean;
  zooms?: boolean;
  /** Пустая строка в поле сбрасывает его к пресету. */
  look?: Partial<Record<keyof CaptionLook, string | boolean | null>>;
}
