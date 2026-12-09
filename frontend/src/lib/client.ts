import { ApiError, request, uploadPart } from "./api";
import type {
  ExportQueueItem,
  ExportRecord,
  UsageSummary,
  ClaimDigest,
  AdConcept,
  Storyboard,
  Product,
  ProductAttribute,
  ProductClaim,
  Asset,
  AssetAccess,
  BrandKit,
  ClipCandidate,
  Job,
  JobProgress,
  MotionPreset,
  Project,
  Segment,
  TokenPair,
  Transcript,
  UploadPlan,
  User,
  Workspace,
} from "./types";

export { ApiError, uploadPart };

export const api = {
  motion: {
    presets: () => request<MotionPreset[]>("/motion/presets"),
  },
  auth: {
    login: (email: string, password: string) =>
      request<TokenPair>("/auth/login", { method: "POST", body: { email, password }, token: null }),
    register: (email: string, password: string, displayName: string) =>
      request<{ user: User; tokens: TokenPair; email_confirmation_token: string | null }>(
        "/auth/register",
        {
          method: "POST",
          body: { email, password, display_name: displayName || null },
          token: null,
        },
      ),
    me: () => request<{ user: User; workspace_ids: string[] }>("/auth/me"),
  },
  workspaces: {
    list: () => request<Workspace[]>("/workspaces"),
  },
  brandKits: {
    list: (workspaceId: string) =>
      request<BrandKit[]>(`/brand-kits?workspace_id=${encodeURIComponent(workspaceId)}`),
    uploadLogo: (kitId: string, payload: Record<string, unknown>) =>
      request<{ brand_kit_id: string; asset_id: string; provider: string; preview: string }>(
        `/brand-kits/${kitId}/logo/upload`,
        { method: "POST", body: payload },
      ),
    generateLogo: (kitId: string, payload: Record<string, unknown>) =>
      request<{ brand_kit_id: string; asset_id: string; provider: string; preview: string }>(
        `/brand-kits/${kitId}/logo/generate`,
        { method: "POST", body: payload },
      ),
    create: (workspaceId: string, payload: Record<string, unknown>) =>
      request<BrandKit>("/brand-kits", {
        method: "POST",
        body: { workspace_id: workspaceId, ...payload },
      }),
    update: (brandKitId: string, payload: Record<string, unknown>) =>
      request<BrandKit>(`/brand-kits/${brandKitId}`, { method: "PATCH", body: payload }),
  },
  projects: {
    list: (workspaceId: string) =>
      request<Project[]>(`/projects?workspace_id=${encodeURIComponent(workspaceId)}`),
    get: (projectId: string) => request<Project>(`/projects/${projectId}`),
    create: (payload: {
      workspace_id: string;
      workflow_type: "repurpose" | "product_ads";
      title: string;
      settings?: Record<string, unknown>;
    }) => request<Project>("/projects", { method: "POST", body: payload }),
    update: (projectId: string, payload: Record<string, unknown>) =>
      request<Project>(`/projects/${projectId}`, { method: "PATCH", body: payload }),
    archive: (projectId: string) =>
      request<Project>(`/projects/${projectId}/archive`, { method: "POST" }),
    remove: (projectId: string) => request<void>(`/projects/${projectId}`, { method: "DELETE" }),
  },
  assets: {
    listForWorkspace: (workspaceId: string) =>
      request<Asset[]>(`/assets?workspace_id=${encodeURIComponent(workspaceId)}`),
    listForProject: (workspaceId: string, projectId: string) =>
      request<Asset[]>(
        `/assets?workspace_id=${encodeURIComponent(workspaceId)}&project_id=${encodeURIComponent(projectId)}`,
      ),
    accessUrl: (assetId: string) =>
      request<AssetAccess>(`/assets/${assetId}/access-url`, { method: "POST" }),
    remove: (assetId: string) => request<void>(`/assets/${assetId}`, { method: "DELETE" }),
    initiate: (payload: {
      workspace_id: string;
      project_id: string;
      asset_type: string;
      filename: string;
      mime_type: string;
      size_bytes: number;
    }) => request<UploadPlan>("/assets/upload/initiate", { method: "POST", body: payload }),
    complete: (uploadId: string) =>
      request<Asset>("/assets/upload/complete", {
        method: "POST",
        body: { upload_id: uploadId },
      }),
  },
  jobs: {
    get: (jobId: string) => request<Job>(`/jobs/${jobId}`),
    listForProject: (workspaceId: string, projectId: string) =>
      request<Job[]>(
        `/jobs?workspace_id=${encodeURIComponent(workspaceId)}&project_id=${encodeURIComponent(projectId)}`,
      ),
  },
  repurpose: {
    analyze: (projectId: string, payload: { asset_id?: string; language?: string | null }) =>
      request<Job>(`/projects/${projectId}/repurpose/analyze`, {
        method: "POST",
        body: payload,
      }),
    transcript: (projectId: string) =>
      request<Transcript>(`/projects/${projectId}/transcript`),
    updateSegment: (segmentId: string, text: string) =>
      request<Segment>(`/transcript/segments/${segmentId}`, {
        method: "PATCH",
        body: { text },
      }),
  },
  ads: {
    createBrief: (productId: string, payload: Record<string, unknown>) =>
      request<{ id: string }>(`/products/${productId}/ad-briefs`, { method: "POST", body: payload }),
    concepts: (productId: string, briefId: string) =>
      request<AdConcept[]>(`/products/${productId}/ad-briefs/${briefId}/generate-concepts`, {
        method: "POST",
      }),
    storyboard: (conceptId: string) =>
      request<Storyboard>(`/ad-concepts/${conceptId}/generate-storyboard`, { method: "POST" }),
    updateConcept: (conceptId: string, payload: Record<string, unknown>) =>
      request<AdConcept>(`/ad-concepts/${conceptId}`, { method: "PATCH", body: payload }),
    render: (conceptId: string) =>
      request<Job>(`/ad-concepts/${conceptId}/render`, { method: "POST" }),
  },  usage: {
    get: (workspaceId: string) =>
      request<UsageSummary>(`/usage?workspace_id=${encodeURIComponent(workspaceId)}`),
  },  products: {
    list: (workspaceId: string) =>
      request<Product[]>(`/products?workspace_id=${encodeURIComponent(workspaceId)}`),
    create: (workspaceId: string, payload: Record<string, unknown>) =>
      request<Product>("/products", { method: "POST", body: { workspace_id: workspaceId, ...payload } }),
    facts: (productId: string) => request<ProductAttribute[]>(`/products/${productId}/facts`),
    exports: (productId: string) =>
      request<ExportRecord[]>(`/products/${productId}/exports`),
    claims: (productId: string) => request<ClaimDigest>(`/products/${productId}/claims`),
    confirm: (productId: string, claimId: string, payload: Record<string, unknown>) =>
      request<ProductClaim>(`/products/${productId}/claims/${claimId}/confirm`, {
        method: "POST",
        body: payload,
      }),
    extractFacts: (productId: string) =>
      request<Job>(`/products/${productId}/extract-facts`, { method: "POST" }),
  },  exports: {
    renderClip: (clipId: string) =>
      request<Job>(`/clip-candidates/${clipId}/render`, { method: "POST" }),
    renderProject: (projectId: string, clipIds?: string[]) =>
      request<Job[]>(`/projects/${projectId}/render`, {
        method: "POST",
        body: clipIds && clipIds.length > 0 ? { clip_ids: clipIds } : {},
      }),
    queue: (projectId: string) =>
      request<ExportQueueItem[]>(`/projects/${projectId}/export-queue`),
    remove: (exportId: string) =>
      request<{ deleted: boolean }>(`/exports/${exportId}`, { method: "DELETE" }),
    list: (projectId: string) =>
      request<ExportRecord[]>(`/projects/${projectId}/exports`),
    zip: (projectId: string) =>
      request<ExportRecord>(`/projects/${projectId}/exports/zip`, { method: "POST" }),
    downloadUrl: (exportId: string) =>
      request<{ url: string; expires_at: string }>(`/exports/${exportId}/download-url`, {
        method: "POST",
      }),
  },  clips: {
    list: (projectId: string) => request<ClipCandidate[]>(`/projects/${projectId}/clip-candidates`),
    analyze: (projectId: string, payload: { instructions?: string | null; max_candidates?: number }) =>
      request<Job>(`/projects/${projectId}/clips/analyze`, { method: "POST", body: payload }),
    update: (clipId: string, payload: Record<string, unknown>) =>
      request<ClipCandidate>(`/clip-candidates/${clipId}`, { method: "PATCH", body: payload }),
    remove: (clipId: string) => request<void>(`/clip-candidates/${clipId}`, { method: "DELETE" }),
    renderPreview: (clipId: string, payload: { crop_mode?: string; crop_offset?: number }) =>
      request<Job>(`/clip-candidates/${clipId}/preview`, { method: "POST", body: payload }),
    previewUrl: (clipId: string) =>
      request<{ url: string; expires_at: string }>(`/clip-candidates/${clipId}/preview-url`, {
        method: "POST",
      }),
  },
};

export type { JobProgress };
