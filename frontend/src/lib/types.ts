export type WorkflowType = "repurpose" | "product_ads";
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
  created_at: string;
}
export interface BrandKit {
  id: string;
  workspace_id: string;
  name: string;
  logo_asset_id: string | null;
  colors_json: Record<string, string>;
  font_config: Record<string, unknown>;
  caption_config: Record<string, unknown>;
  motion_preset: string;
  logo_position: string;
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
export interface Product {
  id: string;
  workspace_id: string;
  name: string;
  brand: string | null;
  category: string | null;
  language: string;
  description: string;
  price: number | null;
  currency: string | null;
  created_at: string;
}

export interface ProductAttribute {
  id: string;
  attribute_name: string;
  attribute_value: string;
  source_type: string;
  status: string;
}

export interface ProductClaim {
  id: string;
  claim_text: string;
  claim_type: string;
  status: string;
  evidence_reference: string | null;
  note: string | null;
}

export interface ClaimDigest {
  summary: {
    total: number;
    usable: number;
    blocked: number;
    by_status: Record<string, number>;
  };
  claims: ProductClaim[];
}
export interface AdConcept {
  id: string;
  ad_brief_id: string;
  title: string;
  hook: string;
  script: string;
  concept_type: string;
  status: string;
  used_claim_ids: string[];
  warnings: { code: string; message: string }[];
}

export interface StoryboardScene {
  id: string;
  scene_index: number;
  duration_ms: number;
  voiceover_text: string;
  on_screen_text: string;
  visual_layout: string;
  source_claim_ids: string[];
}

export interface Storyboard {
  id: string;
  ad_concept_id: string;
  version: number;
  status: string;
  total_duration_ms: number;
  scenes: StoryboardScene[];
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