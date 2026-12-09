"use client";

import { ArrowLeft, Check, Loader2, Wand2 } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useRef, useState } from "react";

import { AppShell } from "@/components/app-shell";
import { CandidatesList } from "@/components/candidates-list";
import { CaptionStyleCard } from "@/components/caption-style-card";
import { ClipPlayer } from "@/components/clip-player";
import { ExportsPanel } from "@/components/exports-panel";
import { JobProgress, type JobState } from "@/components/job-progress";
import { TranscriptPanel } from "@/components/transcript-panel";
import { UploadPanel } from "@/components/upload-panel";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Textarea } from "@/components/ui/input";
import { useAuth } from "@/lib/auth";
import { api, ApiError } from "@/lib/client";
import { useI18n } from "@/lib/i18n";
import { streamJobProgress } from "@/lib/sse";
import type { Asset, ClipCandidate, Job, Project, Segment, Transcript } from "@/lib/types";

export default function ProjectPage() {
  const params = useParams<{ id: string }>();
  const projectId = params.id;
  const { t } = useI18n();
  const { workspace, token } = useAuth();

  const [project, setProject] = useState<Project | null>(null);
  const [asset, setAsset] = useState<Asset | null>(null);
  const [transcript, setTranscript] = useState<Transcript | null>(null);
  const [clips, setClips] = useState<ClipCandidate[]>([]);
  const [job, setJob] = useState<JobState | null>(null);
  const [instructions, setInstructions] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [accessUrl, setAccessUrl] = useState<string | null>(null);
  const [preview, setPreview] = useState<ClipCandidate | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const streaming = useRef(false);

  const reloadClips = useCallback(async () => {
    setClips(await api.clips.list(projectId));
  }, [projectId]);

  const reloadTranscript = useCallback(async () => {
    try {
      setTranscript(await api.repurpose.transcript(projectId));
    } catch (caught) {
      if (caught instanceof ApiError && caught.status === 404) setTranscript(null);
      else throw caught;
    }
  }, [projectId]);

  const reloadAll = useCallback(async () => {
    await Promise.all([reloadTranscript(), reloadClips()]);
  }, [reloadClips, reloadTranscript]);

  const trackJob = useCallback(
    async (jobId: string, taskType: string) => {
      if (!token || streaming.current) return;
      streaming.current = true;
      setJob({ id: jobId, taskType, status: "queued", progress: 0, message: null, errorMessage: null });

      try {
        await streamJobProgress(jobId, {
          token,
          onProgress: (progress) =>
            setJob((previous) => ({
              id: jobId,
              taskType: previous?.taskType ?? taskType,
              status: progress.status,
              progress: progress.progress,
              message: progress.message,
              errorMessage: progress.error_message,
            })),
        });

        const detail: Job = await api.jobs.get(jobId);
        setJob({
          id: detail.id,
          taskType: detail.task_type,
          status: detail.status,
          progress: detail.progress,
          message: detail.progress_message,
          errorMessage: detail.user_safe_error_message,
        });

        const chained = detail.result?.clip_job_id;
        if (typeof chained === "string") {
          // Транскрипция поставила поиск клипов: показываем и его прогресс.
          await reloadTranscript();
          streaming.current = false;
          await trackJob(chained, "clip.analyze");
          return;
        }
        await reloadAll();
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : t("error.generic"));
      } finally {
        streaming.current = false;
      }
    },
    [token, reloadAll, reloadTranscript, t],
  );

  useEffect(() => {
    if (!workspace) return;
    let cancelled = false;

    async function load() {
      try {
        const [loadedProject, assets, loadedClips, jobs] = await Promise.all([
          api.projects.get(projectId),
          api.assets.listForProject(workspace!.id, projectId),
          api.clips.list(projectId),
          api.jobs.listForProject(workspace!.id, projectId),
        ]);
        if (cancelled) return;
        setProject(loadedProject);
        setAsset(assets[0] ?? null);
        setClips(loadedClips);
        await reloadTranscript();

        const active = jobs.find(
          (item) => item.status === "queued" || item.status === "running",
        );
        if (active) void trackJob(active.id, active.task_type);
      } catch (caught) {
        if (!cancelled) {
          setError(caught instanceof Error ? caught.message : t("error.generic"));
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }

    void load();
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [workspace, projectId]);

  async function startAnalysis() {
    if (!asset) return;
    setError(null);
    try {
      const started = await api.repurpose.analyze(projectId, {
        asset_id: asset.id,
        language: null,
      });
      await trackJob(started.id, started.task_type);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    }
  }


  async function acceptAllClips() {
    const proposed = clips.filter((clip) => clip.status === "proposed");
    if (proposed.length === 0) return;
    await Promise.all(
      proposed.map((clip) => api.clips.update(clip.id, { status: "accepted" })),
    );
    await reloadClips();
  }

  async function reanalyzeClips() {
    setError(null);
    try {
      const started = await api.clips.analyze(projectId, {
        instructions: instructions.trim() || null,
        max_candidates: 8,
      });
      await trackJob(started.id, started.task_type);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    }
  }

  // Ссылка на исходник нужна плееру: браузер не может отправить заголовок Authorization.
  useEffect(() => {
    if (!asset || asset.status !== "ready") {
      setAccessUrl(null);
      return;
    }
    let cancelled = false;
    api.assets
      .accessUrl(asset.id)
      .then((granted) => {
        if (!cancelled) setAccessUrl(granted.url);
      })
      .catch(() => {
        if (!cancelled) setAccessUrl(null);
      });
    return () => {
      cancelled = true;
    };
  }, [asset]);

  async function applyToSelected(status: "accepted" | "rejected") {
    const ids = Array.from(selected);
    await Promise.all(ids.map((id) => api.clips.update(id, { status })));
    const refreshed = await api.clips.list(projectId);
    setClips(refreshed);
    setSelected(new Set());
  }

  const busy = job?.status === "queued" || job?.status === "running";

  return (
    <AppShell>
      <div className="mb-6">
        <Link
          href="/dashboard"
          className="inline-flex items-center gap-1.5 text-xs text-muted hover:text-ink"
        >
          <ArrowLeft size={14} />
          {t("nav.projects")}
        </Link>
        <div className="mt-3 flex flex-wrap items-center gap-3">
          <h1 className="text-2xl font-semibold tracking-tight">
            {loading ? t("common.loading") : project?.title}
          </h1>
          {project && <Badge tone="outline">{project.status}</Badge>}
        </div>
      </div>

      {error && (
        <div className="mb-6 rounded-lg border border-danger/30 bg-danger/10 px-4 py-3 text-sm text-danger">
          {error}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.15fr)]">
        <div className="space-y-6">
          <UploadPanel
            workspaceId={workspace?.id ?? ""}
            projectId={projectId}
            asset={asset}
            onUploaded={(uploaded) => {
              setAsset(uploaded);
              setError(null);
            }}
          />

          <Card>
            <CardHeader>
              <div>
                <CardTitle>{t("project.upload.title")}</CardTitle>
                <CardDescription>{preview ? preview.title : t("project.player.empty")}</CardDescription>
              </div>
            </CardHeader>
            <ClipPlayer
              src={accessUrl}
              startMs={preview?.start_ms ?? null}
              endMs={preview?.end_ms ?? null}
              title={preview?.title}
            />
          </Card>

          <Card>
            <CardHeader>
              <div>
                <CardTitle>{t("project.analyze")}</CardTitle>
                <CardDescription>{t("project.analyze.hint")}</CardDescription>
              </div>
              <Wand2 size={18} className="text-muted" />
            </CardHeader>
            <Button
              className="w-full"
              disabled={!asset || asset.status !== "ready" || busy}
              onClick={() => void startAnalysis()}
            >
              {busy ? (
                <>
                  <Loader2 size={15} className="animate-spin" />
                  {t("project.analyzing")}
                </>
              ) : (
                <>
                  <Wand2 size={15} />
                  {t("project.analyze")}
                </>
              )}
            </Button>

            <div className="mt-4">
              <Button
                variant="secondary"
                className="w-full"
                disabled={!transcript || busy}
                onClick={() => void reanalyzeClips()}
              >
                {t("project.candidates.reanalyze")}
              </Button>
            </div>
          </Card>

          <JobProgress job={job} />
        </div>

        <div className="space-y-6">
          <CaptionStyleCard projectId={projectId} clips={clips} selected={selected} onSaved={(updated) => setClips((current) => current.map((clip) => updated.find((item) => item.id === clip.id) ?? clip))} />
          <ExportsPanel projectId={projectId} />

          <TranscriptPanel
            transcript={transcript}
            onSegmentSaved={(updated: Segment) =>
              setTranscript((current) =>
                current
                  ? {
                      ...current,
                      segments: current.segments.map((segment) =>
                        segment.id === updated.id ? updated : segment,
                      ),
                    }
                  : current,
              )
            }
          />

          <div className="flex justify-end">
            <Button
              size="sm"
              variant="secondary"
              disabled={busy || clips.every((clip) => clip.status !== "proposed")}
              onClick={() => void acceptAllClips()}
            >
              <Check size={13} />
              {t("project.candidates.acceptAll")}
            </Button>
          </div>

          <CandidatesList
            clips={clips}
            selected={selected}
            onToggleSelect={(clipId) =>
              setSelected((current) => {
                const next = new Set(current);
                if (next.has(clipId)) next.delete(clipId);
                else next.add(clipId);
                return next;
              })
            }
            onPreview={(clip) => setPreview(clip)}
            onChange={(updated) =>
              setClips((current) =>
                current.map((clip) => (clip.id === updated.id ? updated : clip)),
              )
            }
            onReload={() => void reloadClips()}
          />

          {selected.size > 0 && (
            <div className="sticky bottom-4 flex flex-wrap items-center gap-2 rounded-xl border border-accent/40 bg-surface/95 px-4 py-3 backdrop-blur">
              <span className="text-sm text-ink">
                {selected.size} {t("project.batch.selected")}
              </span>
              <div className="ml-auto flex flex-wrap gap-2">
                <Button size="sm" onClick={() => void applyToSelected("accepted")}>
                  {t("project.batch.acceptSelected")}
                </Button>
                <Button
                  size="sm"
                  variant="secondary"
                  onClick={() => void applyToSelected("rejected")}
                >
                  {t("project.batch.rejectSelected")}
                </Button>
                <Button size="sm" variant="ghost" onClick={() => setSelected(new Set())}>
                  {t("project.batch.clear")}
                </Button>
              </div>
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}
