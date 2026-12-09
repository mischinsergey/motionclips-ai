"use client";

import { Clapperboard, Download, FileArchive, Loader2, Play, Video } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { API_BASE } from "@/lib/api";
import { api } from "@/lib/client";
import { formatBytes, formatDuration } from "@/lib/cn";
import { useI18n } from "@/lib/i18n";
import type { ExportRecord } from "@/lib/types";

/** Export Center проекта: список готовых файлов, скачивание и ZIP-архив. */
export function ExportsPanel({ projectId }: { projectId: string }) {
  const { t } = useI18n();
  const [exports, setExports] = useState<ExportRecord[]>([]);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setExports(await api.exports.list(projectId));
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : t("error.generic"));
    }
  }, [projectId, t]);

  useEffect(() => {
    void load();
  }, [load]);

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
    setError(null);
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

  return (
    <Card>
      <CardHeader>
        <div>
          <CardTitle>{t("exports.title")}</CardTitle>
          <CardDescription>
            {exports.length > 0 ? `${exports.length} · ${t("exports.hint")}` : t("exports.empty")}
          </CardDescription>
        </div>
        <Button
          size="sm"
          variant="secondary"
          disabled={exports.length === 0 || busy === "zip"}
          onClick={() => void buildZip()}
        >
          {busy === "zip" ? (
            <Loader2 size={13} className="animate-spin" />
          ) : (
            <FileArchive size={13} />
          )}
          {t("exports.zip")}
        </Button>
      </CardHeader>

      {error && <p className="mb-2 text-xs text-danger">{error}</p>}

      <ul className="divide-y divide-line/60">
        {exports.map((record) => (
          <li key={record.id} className="flex flex-wrap items-center gap-3 py-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-elevated text-muted">
              {record.codec === "zip" ? <FileArchive size={15} /> : <Video size={15} />}
            </span>
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm text-ink">{record.title || record.id}</p>
              <p className="text-[11px] text-muted">
                {record.codec.toUpperCase()} · {record.width}×{record.height} ·{" "}
                {formatDuration(record.duration_ms)} · {formatBytes(record.file_size)}
              </p>
            </div>
            <Button
              size="sm"
              variant="outline"
              disabled={busy === record.id}
              onClick={() => void download(record)}
            >
              <Download size={13} />
              {t("exports.download")}
            </Button>
          </li>
        ))}
      </ul>

      {exports.length === 0 && (
        <p className="py-4 text-center text-sm text-muted">{t("exports.empty")}</p>
      )}
    </Card>
  );
}
