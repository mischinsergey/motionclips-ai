"use client";

import { Download, FileArchive, Loader2, Play, Trash2, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { API_BASE } from "@/lib/api";
import { api } from "@/lib/client";
import { formatBytes, formatDuration } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { ExportQueueItem, ExportRecord } from "@/lib/types";

const STATE_TONE: Record<string, "neutral" | "accent" | "positive" | "danger"> = {
  idle: "neutral",
  rendering: "accent",
  ready: "positive",
  failed: "danger",
};

/** Export Center: очередь принятых клипов, рендер по одному и всех, удаление файлов. */
export function ExportsPanel({ projectId }: { projectId: string }) {
  const { t } = useI18n();
  const [queue, setQueue] = useState<ExportQueueItem[]>([]);
  const [exports, setExports] = useState<ExportRecord[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const timer = useRef<ReturnType<typeof setInterval> | null>(null);

  const load = useCallback(async () => {
    try {
      const [items, files] = await Promise.all([
        api.exports.queue(projectId),
        api.exports.list(projectId),
      ]);
      setQueue(items);
      setExports(files);
      setError(null);
      return items;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
      return [];
    }
  }, [projectId, t]);

  useEffect(() => {
    void load();
  }, [load]);

  // Очередь опрашивается всегда: принятый клип должен появиться здесь без перезагрузки
  // страницы. Во время рендера опрос чаще, чтобы прогресс шёл плавно.
  useEffect(() => {
    const active = queue.some((item) => item.state === "rendering");
    if (timer.current) {
      clearInterval(timer.current);
      timer.current = null;
    }
    timer.current = setInterval(() => void load(), active ? 1500 : 3000);
    return () => {
      if (timer.current) clearInterval(timer.current);
    };
  }, [queue, load]);

  async function renderOne(item: ExportQueueItem) {
    setBusy(item.clip_id);
    try {
      await api.exports.renderClip(item.clip_id);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    } finally {
      setBusy(null);
    }
  }

  async function renderAll() {
    setBusy("all");
    setError(null);
    try {
      const jobs = await api.exports.renderProject(projectId);
      if (jobs.length === 0) setError(t("exports.noJobs"));
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    } finally {
      setBusy(null);
    }
  }

  async function removeFromQueue(item: ExportQueueItem) {
    setBusy(item.clip_id);
    try {
      await api.clips.update(item.clip_id, { status: "rejected" });
      await load();
    } finally {
      setBusy(null);
    }
  }

  async function deleteFile(record: ExportRecord) {
    setBusy(record.id);
    try {
      await api.exports.remove(record.id);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    } finally {
      setBusy(null);
    }
  }

  async function download(record: ExportRecord) {
    setBusy(record.id);
    try {
      const granted = await api.exports.downloadUrl(record.id);
      const href = granted.url.startsWith("http") ? granted.url : `${API_BASE}${granted.url}`;
      window.open(href, "_blank", "noopener");
    } finally {
      setBusy(null);
    }
  }

  async function buildZip() {
    setBusy("zip");
    try {
      const record = await api.exports.zip(projectId);
      await load();
      await download(record);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    } finally {
      setBusy(null);
    }
  }

  const ready = queue.filter((item) => item.state === "ready").length;

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>{t("exports.title")}</CardTitle>
          <CardDescription>
            {queue.length === 0
              ? t("exports.queueEmpty")
              : `${t("exports.inQueue")}: ${queue.length} · ${t("exports.readyCount")}: ${ready}`}
          </CardDescription>
        </div>
        <div className="flex gap-2">
          <Button size="sm" disabled={busy === "all" || queue.length === 0} onClick={() => void renderAll()}>
            {busy === "all" ? <Loader2 size={13} className="animate-spin" /> : <Play size={13} />}
            {t("exports.renderAll")}
          </Button>
          <Button
            size="sm"
            variant="secondary"
            disabled={exports.length === 0 || busy === "zip"}
            onClick={() => void buildZip()}
          >
            {busy === "zip" ? <Loader2 size={13} className="animate-spin" /> : <FileArchive size={13} />}
            {t("exports.zip")}
          </Button>
        </div>
      </CardHeader>

      {error && <p className="mb-2 text-xs text-danger">{error}</p>}

      <ul className="divide-y divide-line/60">
        {queue.map((item) => (
          <li key={item.clip_id} className="py-2.5">
            <div className="flex flex-wrap items-center gap-3">
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm text-ink">{item.title || item.clip_id}</p>
                <p className="text-[11px] text-muted">
                  {formatDuration(item.duration_ms)}
                  {item.state === "ready" && item.export_size > 0
                    ? ` · ${formatBytes(item.export_size)}`
                    : ""}
                  {item.state === "failed" && item.error ? ` · ${item.error}` : ""}
                </p>
              </div>
              <Badge tone={STATE_TONE[item.state] ?? "neutral"}>{t(`exports.state.${item.state}`)}</Badge>

              {item.state === "rendering" ? (
                <div className="flex items-center gap-2">
                  <div className="h-1.5 w-24 overflow-hidden rounded-full bg-elevated">
                    <div
                      className="h-full rounded-full bg-accent transition-all"
                      style={{ width: `${Math.max(4, item.progress)}%` }}
                    />
                  </div>
                  <span className="w-9 text-right text-[11px] tabular-nums text-muted">
                    {item.progress}%
                  </span>
                </div>
              ) : (
                <Button
                  size="sm"
                  variant="outline"
                  disabled={busy === item.clip_id}
                  onClick={() => void renderOne(item)}
                >
                  <Play size={13} />
                  {item.state === "ready" ? t("exports.rerender") : t("exports.render")}
                </Button>
              )}

              {item.state === "ready" && item.export_id && (
                <Button
                  size="sm"
                  variant="ghost"
                  disabled={busy === item.export_id}
                  onClick={() => {
                    const record = exports.find((row) => row.id === item.export_id);
                    if (record) void download(record);
                  }}
                >
                  <Download size={13} />
                </Button>
              )}

              <Button
                size="sm"
                variant="ghost"
                title={t("exports.removeFromQueue")}
                disabled={busy === item.clip_id}
                onClick={() => void removeFromQueue(item)}
              >
                <X size={13} />
              </Button>
            </div>
          </li>
        ))}
        {queue.length === 0 && (
          <li className="py-4 text-center text-sm text-muted">{t("exports.queueEmpty")}</li>
        )}
      </ul>

      {exports.filter((record) => record.codec === "zip").length > 0 && (
        <>
          <p className="mt-4 text-xs font-medium uppercase tracking-wide text-muted">
            {t("exports.archives")}
          </p>
          <ul className="divide-y divide-line/60">
            {exports
              .filter((record) => record.codec === "zip")
              .map((record) => (
                <li key={record.id} className="flex items-center gap-3 py-2">
                  <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-elevated text-muted">
                    <FileArchive size={15} />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="truncate text-sm text-ink">{record.title || record.id}</p>
                    <p className="text-[11px] text-muted">{formatBytes(record.file_size)}</p>
                  </div>
                  <Button size="sm" variant="outline" onClick={() => void download(record)}>
                    <Download size={13} />
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    disabled={busy === record.id}
                    onClick={() => void deleteFile(record)}
                  >
                    <Trash2 size={13} />
                  </Button>
                </li>
              ))}
          </ul>
        </>
      )}
    </Card>
  );
}
